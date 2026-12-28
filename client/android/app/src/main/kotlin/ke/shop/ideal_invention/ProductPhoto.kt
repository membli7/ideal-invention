package ke.shop.ideal_invention

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import java.io.ByteArrayOutputStream

internal object ProductPhoto {
    const val INPUT_LIMIT = 8 * 1024 * 1024
    private const val SIDE = 1024

    // Inspect bounds first, then subsample before rotating on low-memory phones.
    fun prepare(bytes: ByteArray): ByteArray {
        require(bytes.size in 5..INPUT_LIMIT)
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)
        val w = options.outWidth
        val h = options.outHeight
        require(options.outMimeType == "image/jpeg")
        require(w in 1..8192 && h in 1..8192 && w * h <= 16777216)
        val orientation = bytes.inputStream().use {
            ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)
        }
        options.inJustDecodeBounds = false
        var sample = 1
        while (maxOf(w, h) > SIDE * sample * 2) sample *= 2
        options.inSampleSize = sample
        val decoded = requireNotNull(BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options))
        try {
            val transform = Matrix().apply {
                when (orientation) {
                    ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> setScale(-1f, 1f)
                    ExifInterface.ORIENTATION_ROTATE_180 -> setRotate(180f)
                    ExifInterface.ORIENTATION_FLIP_VERTICAL -> setScale(1f, -1f)
                    ExifInterface.ORIENTATION_TRANSPOSE -> { setRotate(90f); postScale(-1f, 1f) }
                    ExifInterface.ORIENTATION_ROTATE_90 -> setRotate(90f)
                    ExifInterface.ORIENTATION_TRANSVERSE -> { setRotate(-90f); postScale(-1f, 1f) }
                    ExifInterface.ORIENTATION_ROTATE_270 -> setRotate(-90f)
                }
                val longest = maxOf(decoded.width, decoded.height)
                if (longest > SIDE) {
                    val scale = SIDE.toFloat() / longest
                    postScale(scale, scale)
                }
            }
            val image = Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, transform, true)
            try {
                val out = ByteArrayOutputStream()
                require(image.compress(Bitmap.CompressFormat.JPEG, 85, out))
                return out.toByteArray()
            } finally {
                if (image !== decoded) image.recycle()
            }
        } finally {
            decoded.recycle()
        }
    }
}
