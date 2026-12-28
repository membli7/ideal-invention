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
                    else -> choose(result, PICK_CSV)
                }
            }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "ke.shop.ideal_invention/photo")
            .setMethodCallHandler { call, result ->
                when {
                    pending != null -> result.error("busy", null, null)
                    call.method == "choose" -> choose(result, PICK_PHOTO)
                    call.method == "prepare" && call.arguments is ByteArray -> {
                        val bytes = call.arguments as ByteArray
                        pending = result
                        read(result, true) { bytes }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun choose(result: MethodChannel.Result, code: Int) {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            if (code == PICK_PHOTO) {
                type = "image/jpeg"
            } else {
                type = "*/*"
                putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("text/csv", "application/csv", "text/plain"))
            }
            putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        }
        pending = result
        try {
            startActivityForResult(intent, code)
        } catch (_: RuntimeException) {
            pending = null
            result.error("read_error", null, null)
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode != PICK_CSV && requestCode != PICK_PHOTO) {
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
        val photo = requestCode == PICK_PHOTO
        read(result, photo) { limit ->
            contentResolver.openInputStream(uri)?.use { stream ->
                val buffer = ByteArray(limit + 1)
                var length = 0
                while (length < buffer.size) {
                    val n = stream.read(buffer, length, buffer.size - length)
                    if (n < 0) break
                    if (n == 0) throw IOException()
                    length += n
                }
                buffer.copyOf(length)
            }
        }
    }

    private fun read(result: MethodChannel.Result, photo: Boolean, source: (Int) -> ByteArray?) {
        reader.execute {
            val limit = if (photo) ProductPhoto.INPUT_LIMIT else MAX_BYTES
            var tooLarge = false
            val bytes = try {
                val raw = requireNotNull(source(limit))
                tooLarge = raw.size > limit
                when {
                    tooLarge -> null
                    photo -> ProductPhoto.prepare(raw)
                    else -> raw
                }
            } catch (_: Exception) {
                null
            }
            runOnUiThread {
                if (pending === result) {
                    pending = null
                    when {
                        tooLarge -> result.error("too_large", null, null)
                        bytes == null -> result.error("read_error", null, null)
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
        const val PICK_PHOTO = 4902
        const val MAX_BYTES = 128 * 1024
    }
}
