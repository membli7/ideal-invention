package ke.shop.ideal_invention

import android.app.Activity
import android.content.ContentResolver
import android.content.Intent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.IOException
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    private val reader = Executors.newSingleThreadExecutor()
    private var pending: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "ke.shop.ideal_invention/csv")
            .setMethodCallHandler { call, result ->
                when {
                    call.method != "choose" -> result.notImplemented()
                    pending != null -> result.error("busy", null, null)
                    else -> choose(result)
                }
            }
    }

    private fun choose(result: MethodChannel.Result) {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("text/csv", "application/csv", "text/plain"))
            putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        }
        pending = result
        try {
            startActivityForResult(intent, PICK_CSV)
        } catch (_: RuntimeException) {
            pending = null
            result.error("read_error", null, null)
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode != PICK_CSV) {
            super.onActivityResult(requestCode, resultCode, data)
            return
        }
        val result = pending ?: return
        val uri = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null ||
            uri.scheme != ContentResolver.SCHEME_CONTENT) {
            pending = null
            if (resultCode == Activity.RESULT_CANCELED) result.success(null)
            else result.error("read_error", null, null)
            return
        }
        reader.execute {
            val bytes = try {
                contentResolver.openInputStream(uri)?.use { stream ->
                    val buffer = ByteArray(MAX_BYTES + 1)
                    var length = 0
                    while (length < buffer.size) {
                        val n = stream.read(buffer, length, buffer.size - length)
                        if (n < 0) break
                        if (n == 0) throw IOException()
                        length += n
                    }
                    buffer.copyOf(length)
                }
            } catch (_: Exception) {
                null
            }
            runOnUiThread {
                if (pending === result) {
                    pending = null
                    when {
                        bytes == null -> result.error("read_error", null, null)
                        bytes.size > MAX_BYTES -> result.error("too_large", null, null)
                        else -> result.success(bytes)
                    }
                }
            }
        }
    }

    override fun onDestroy() {
        pending = null
        reader.shutdownNow()
        super.onDestroy()
    }

    private companion object {
        const val PICK_CSV = 4901
        const val MAX_BYTES = 128 * 1024
    }
}
