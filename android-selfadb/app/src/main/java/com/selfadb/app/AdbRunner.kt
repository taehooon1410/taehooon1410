package com.selfadb.app

import android.content.Context
import java.io.File

/**
 * adb 바이너리를 앱 프로세스 안에서 실행하는 래퍼.
 *
 * - 바이너리는 jniLibs/arm64-v8a/libadb.so 로 APK 에 들어간다 (nativeLibraryDir 에서 실행).
 * - HOME 을 filesDir 로 돌려서 adb 키(~/.android/adbkey)가 앱 전용 폴더에 생기게 한다.
 * - 무선 디버깅 주소는 기본 127.0.0.1:<포트> (셀프 연결), 앱에서 IP 변경 가능.
 */
object AdbRunner {

    /** adb 최상위 서브커맨드. 여기에 없는 입력은 자동으로 `shell` 뒤에 붙는다. */
    private val TOP_LEVEL = setOf(
        "devices", "connect", "disconnect", "pair", "shell", "push", "pull", "install",
        "uninstall", "logcat", "reboot", "root", "unroot", "remount", "get-state",
        "get-serialno", "forward", "reverse", "sync", "start-server", "kill-server",
        "wait-for-device", "tcpip", "usb", "version", "help", "bugreport", "backup",
        "restore", "sideload", "reconnect", "features", "mdns", "get-devpath"
    )

    /** -s 대상(기기)을 붙이지 않는 서브커맨드 */
    private val NO_TARGET = setOf(
        "devices", "connect", "disconnect", "pair", "start-server", "kill-server",
        "version", "help", "mdns", "reconnect"
    )

    const val BINARY_NAME = "libadb.so"

    fun binary(ctx: Context): File = File(ctx.applicationInfo.nativeLibraryDir, BINARY_NAME)

    fun isInstalled(ctx: Context): Boolean = binary(ctx).let { it.exists() && it.canExecute() }

    const val DEFAULT_HOST = "127.0.0.1"

    /** "호스트:포트" 형태의 대상 문자열 (IPv6 는 [..] 로 감싼다) */
    fun target(host: String, port: Int): String =
        if (host.contains(':') && !host.startsWith("[")) "[$host]:$port" else "$host:$port"

    /** IPv4, 호스트명, IPv6 정도만 허용 (공백/슬래시 등 제외) */
    fun isValidHost(host: String): Boolean =
        host.isNotEmpty() && Regex("^[A-Za-z0-9.\\-:\\[\\]%]+$").matches(host)

    /**
     * 사용자 입력 한 줄을 adb 인자 목록으로 바꾼다.
     *   "adb devices"          -> [devices]
     *   "devices"              -> [devices]
     *   "rm -f /sdcard/a.txt"  -> [-s, T, shell, rm, -f, /sdcard/a.txt]
     *   "adb shell ls /sdcard" -> [-s, T, shell, ls, /sdcard]
     */
    fun buildArgs(line: String, target: String): List<String>? {
        val tokens = tokenize(line).toMutableList()
        if (tokens.firstOrNull() == "adb") tokens.removeAt(0)
        if (tokens.isEmpty()) return null

        val first = tokens[0]
        return if (first in TOP_LEVEL) {
            if (first in NO_TARGET) tokens else listOf("-s", target) + tokens
        } else {
            listOf("-s", target, "shell") + tokens
        }
    }

    /** 따옴표를 존중하는 간단한 공백 분리 */
    fun tokenize(s: String): List<String> {
        val out = mutableListOf<String>()
        val cur = StringBuilder()
        var quote: Char? = null
        var hasToken = false
        for (c in s) {
            when {
                quote != null -> if (c == quote) quote = null else cur.append(c)
                c == '"' || c == '\'' -> { quote = c; hasToken = true }
                c.isWhitespace() -> {
                    if (cur.isNotEmpty() || hasToken) {
                        out += cur.toString()
                        cur.clear()
                        hasToken = false
                    }
                }
                else -> cur.append(c)
            }
        }
        if (cur.isNotEmpty() || hasToken) out += cur.toString()
        return out
    }

    /**
     * adb 실행. 출력(stdout+stderr)을 문자열로 돌려준다.
     * 시간이 넘으면 프로세스를 끊고 그 사실을 덧붙인다 (logcat 같은 끝나지 않는 명령 대비).
     */
    fun run(ctx: Context, args: List<String>, timeoutMs: Long = 60_000L): String {
        val bin = binary(ctx)
        if (!bin.exists()) {
            return "[오류] adb 바이너리가 없습니다: ${bin.absolutePath}\n" +
                "app/src/main/jniLibs/arm64-v8a/libadb.so 에 arm64용 adb를 넣고 다시 빌드하세요."
        }
        if (!bin.canExecute()) {
            return "[오류] adb 바이너리에 실행 권한이 없습니다: ${bin.absolutePath}"
        }

        return try {
            val pb = ProcessBuilder(listOf(bin.absolutePath) + args)
                .redirectErrorStream(true)
            pb.environment().apply {
                put("HOME", ctx.filesDir.absolutePath)
                put("TMPDIR", ctx.cacheDir.absolutePath)
                // 함께 묶인 libtx_*.so 를 찾도록 (RUNPATH 는 제거해 둠)
                put("LD_LIBRARY_PATH", ctx.applicationInfo.nativeLibraryDir)
            }
            pb.directory(ctx.filesDir)

            val process = pb.start()
            val buf = StringBuilder()
            val reader = Thread {
                try {
                    process.inputStream.bufferedReader().forEachLine { buf.append(it).append('\n') }
                } catch (_: Exception) {
                    // 프로세스가 끊기면 읽기도 끝난다
                }
            }
            reader.start()

            val finished = process.waitFor(timeoutMs, java.util.concurrent.TimeUnit.MILLISECONDS)
            if (!finished) {
                process.destroy()
                reader.join(1_000)
                buf.append("[시간 초과: ${timeoutMs / 1000}초 후 중단됨]\n")
            } else {
                reader.join(1_000)
            }
            buf.toString().ifEmpty { "(출력 없음, exit=${if (finished) process.exitValue() else "?"})\n" }
        } catch (e: Exception) {
            "[실행 실패] ${e.javaClass.simpleName}: ${e.message}"
        }
    }
}
