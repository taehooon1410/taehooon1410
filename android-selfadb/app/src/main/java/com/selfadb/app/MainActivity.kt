package com.selfadb.app

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : Activity() {

    companion object {
        private const val PREFS = "selfadb"
        private const val K_HOST = "host"
        private const val K_CONNECT_PORT = "connect_port"
        private const val K_QUICK = "quick_buttons"
        private const val MAX_OUTPUT_CHARS = 20_000
        private const val REQ_PICK_APK = 1001
        private const val LONG_TIMEOUT_MS = 10 * 60_000L
        /** 오래 걸리는 명령 (설치/파일 전송) */
        private val LONG_COMMANDS = setOf("install", "install-multiple", "push", "pull", "sideload", "backup", "restore")

        /** 되돌릴 수 없을 수 있는 명령 → 실행 전 확인 */
        private val DANGER = Regex("(^|\\s)(rm|reboot|dd|mkfs|format|wipe|factory|uninstall|shutdown)(\\s|$)|pm\\s+clear")

        private const val DEFAULT_QUICK =
            "기기 목록|devices\n" +
            "모델명|shell getprop ro.product.model\n" +
            "/sdcard 보기|shell ls /sdcard\n" +
            "최근 로그 50줄|logcat -d -t 50\n" +
            "재부팅|reboot"
    }

    private val prefs by lazy { getSharedPreferences(PREFS, Context.MODE_PRIVATE) }
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()
    private val ui = Handler(Looper.getMainLooper())

    private lateinit var hostEt: EditText
    private lateinit var connectPortEt: EditText
    private lateinit var pairPortEt: EditText
    private lateinit var pairCodeEt: EditText
    private lateinit var manualEt: EditText
    private lateinit var quickBox: LinearLayout
    private lateinit var outputTv: TextView

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(16), dp(16), dp(16))
        }
        val scroll = ScrollView(this).apply { addView(col) }
        setContentView(scroll)

        // ── 연결 ─────────────────────────────────────────
        col.addView(section("1. 무선 디버깅 연결"))
        hostEt = EditText(this).apply {
            hint = "IP 주소 (기본 127.0.0.1)"
            setText(prefs.getString(K_HOST, AdbRunner.DEFAULT_HOST) ?: AdbRunner.DEFAULT_HOST)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine(true)
        }
        col.addView(hostEt)
        connectPortEt = numberField("연결 포트 (무선 디버깅 화면의 IP 주소 및 포트)",
            prefs.getString(K_CONNECT_PORT, "") ?: "")
        col.addView(connectPortEt)
        col.addView(row(
            button("저장") {
                val h = currentHost() ?: return@button
                val p = currentConnectPort() ?: return@button
                prefs.edit().putString(K_HOST, h).putString(K_CONNECT_PORT, p.toString()).apply()
                toast("저장됨: ${AdbRunner.target(h, p)}")
            },
            button("연결") {
                val t = currentTarget() ?: return@button
                execute(listOf("connect", t))
            },
            button("연결 해제") {
                execute(listOf("disconnect"))
            },
        ))
        col.addView(row(
            button("IP 기본값(127.0.0.1)") { hostEt.setText(AdbRunner.DEFAULT_HOST) },
        ))

        col.addView(section("2. 페어링 (최초 1회, 무선 디버깅 '페어링 코드로 기기 페어링')"))
        pairPortEt = numberField("페어링 포트", "")
        pairCodeEt = numberField("페어링 코드 6자리", "")
        col.addView(pairPortEt)
        col.addView(pairCodeEt)
        col.addView(row(
            button("페어링") {
                val host = currentHost() ?: return@button
                val port = parsePort(pairPortEt.text.toString())
                val code = pairCodeEt.text.toString().trim()
                if (port == null || code.isEmpty()) {
                    toast("페어링 포트와 코드를 입력하세요")
                } else {
                    // 코드는 로그에 그대로 남기지 않는다
                    execute(listOf("pair", AdbRunner.target(host, port), code), shown = "pair ${AdbRunner.target(host, port)} ******")
                }
            },
        ))

        // ── 빠른 버튼 ────────────────────────────────────
        col.addView(section("3. 빠른 버튼"))
        quickBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(quickBox)
        col.addView(row(
            button("빠른 버튼 편집") { editQuickButtons() },
        ))
        renderQuickButtons()

        // ── 수동 명령 ────────────────────────────────────
        col.addView(section("4. 수동 명령 (adb 생략 가능, 예: rm -f /sdcard/a.txt)"))
        manualEt = EditText(this).apply {
            hint = "예) devices  /  shell ls /sdcard  /  rm -f /sdcard/tmp.txt"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
            typeface = Typeface.MONOSPACE
            setSingleLine(true)
        }
        col.addView(manualEt)
        col.addView(row(
            button("실행") {
                val line = manualEt.text.toString()
                runLine(line)
            },
            button("APK 선택") { pickApk() },
        ))

        // ── 출력 ─────────────────────────────────────────
        col.addView(section("출력"))
        outputTv = TextView(this).apply {
            typeface = Typeface.MONOSPACE
            textSize = 12f
            setTextIsSelectable(true)
            setPadding(dp(8), dp(8), dp(8), dp(8))
            setBackgroundColor(0xFF111111.toInt())
            setTextColor(0xFFDDFFDD.toInt())
        }
        col.addView(outputTv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        col.addView(row(
            button("출력 지우기") { outputTv.text = "" },
        ))

        if (!AdbRunner.isInstalled(this)) {
            appendOutput("[안내] adb 바이너리가 APK에 없습니다.\n" +
                "    ${AdbRunner.binary(this).absolutePath}\n" +
                "    app/src/main/jniLibs/arm64-v8a/libadb.so 를 넣고 빌드하세요.\n")
        }
    }

    // ── APK 선택 → install 명령 입력 ─────────────────

    private fun pickApk() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            // 분할 APK(base + split_config...)는 여러 개를 한 번에 고른다
            putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        }
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(intent, REQ_PICK_APK)
        } catch (e: Exception) {
            toast("파일 선택기를 열 수 없습니다: ${e.message}")
        }
    }

    @Deprecated("Activity API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_PICK_APK || resultCode != RESULT_OK || data == null) return
        val uris = mutableListOf<Uri>()
        data.clipData?.let { clip -> for (i in 0 until clip.itemCount) uris += clip.getItemAt(i).uri }
        if (uris.isEmpty()) data.data?.let { uris += it }
        if (uris.isEmpty()) return

        appendOutput("\n[APK ${uris.size}개 복사 중...]\n")
        worker.execute {
            val msg = try {
                val dir = java.io.File(cacheDir, "apk").apply { mkdirs() }
                dir.listFiles()?.forEach { it.delete() }   // 이전에 고른 APK 정리
                val files = uris.flatMap { copyToCache(it, dir) }.sortedBy { apkOrder(it.name) }
                require(files.isNotEmpty()) { "APK 파일이 없습니다" }
                val cmd = (if (files.size == 1) "install -r" else "install-multiple -r") +
                    files.joinToString("") { " \"${it.absolutePath}\"" }
                ui.post {
                    // adb 클라이언트(앱 권한)가 읽을 수 있는 경로로 복사한 뒤 명령칸에 채워 준다
                    manualEt.setText(cmd)
                    manualEt.setSelection(manualEt.text.length)
                    toast("명령칸에 입력됨. 옵션 수정 후 '실행'")
                }
                "[APK 준비됨 ${files.size}개]\n" +
                    files.joinToString("") { "  ${it.name} (${it.length() / 1024} KB)\n" } +
                    (if (files.size > 1 && files.none { isBaseApk(it.name) })
                        "  [주의] base APK가 안 보입니다. 분할 APK는 base.apk 와 함께 골라야 합니다.\n" else "") +
                    "  옵션 예: -r 덮어쓰기, -d 다운그레이드, -g 권한 모두 허용, -t 테스트 APK\n"
            } catch (e: Exception) {
                "[APK 복사 실패] ${e.message}\n"
            }
            ui.post { appendOutput(msg) }
        }
    }

    private fun isBaseApk(name: String) = !name.contains("split_", ignoreCase = true) && !name.startsWith("config.")

    /** base 를 먼저, split 은 뒤로 */
    private fun apkOrder(name: String) = if (isBaseApk(name)) 0 else 1

    private fun displayName(uri: Uri): String {
        var name = "selected.apk"
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0)?.let { name = it }
        }
        return name.replace(Regex("[^A-Za-z0-9._-]"), "_")
    }

    private fun uniqueFile(dir: java.io.File, name: String): java.io.File {
        var f = java.io.File(dir, name)
        var i = 1
        while (f.exists()) f = java.io.File(dir, name.removeSuffix(".apk") + "_${i++}.apk")
        return f
    }

    /** .apk 는 그대로, .apks/.xapk/.zip 묶음은 안의 .apk 들을 꺼낸다 */
    private fun copyToCache(uri: Uri, dir: java.io.File): List<java.io.File> {
        val name = displayName(uri)
        val lower = name.lowercase()
        val input = requireNotNull(contentResolver.openInputStream(uri)) { "파일을 열 수 없습니다: $name" }
        if (lower.endsWith(".apks") || lower.endsWith(".xapk") || lower.endsWith(".zip")) {
            val out = mutableListOf<java.io.File>()
            java.util.zip.ZipInputStream(input.buffered()).use { zip ->
                while (true) {
                    val e = zip.nextEntry ?: break
                    val entry = e.name.substringAfterLast('/')
                    if (!e.isDirectory && entry.endsWith(".apk", ignoreCase = true)) {
                        val f = uniqueFile(dir, entry.replace(Regex("[^A-Za-z0-9._-]"), "_"))
                        f.outputStream().use { zip.copyTo(it) }
                        out += f
                    }
                }
            }
            return out
        }
        val f = uniqueFile(dir, if (lower.endsWith(".apk")) name else "$name.apk")
        input.use { i -> f.outputStream().use { i.copyTo(it) } }
        return listOf(f)
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }

    // ── 실행 파이프라인 ───────────────────────────────

    private fun currentHost(): String? {
        val h = hostEt.text.toString().trim()
        if (!AdbRunner.isValidHost(h)) { toast("IP 주소를 확인하세요 (예: 127.0.0.1)"); return null }
        return h
    }

    private fun currentTarget(): String? {
        val h = currentHost() ?: return null
        val p = currentConnectPort() ?: return null
        return AdbRunner.target(h, p)
    }

    private fun currentConnectPort(): Int? {
        val p = parsePort(connectPortEt.text.toString())
        if (p == null) toast("연결 포트를 1~65535 숫자로 입력하세요")
        return p
    }

    /** 수동 입력 / 빠른 버튼 공통 경로. 대상 기기는 IP:연결 포트로 고정된다. */
    private fun runLine(line: String) {
        val target = currentTarget() ?: return
        val tokens = AdbRunner.tokenize(line).let { if (it.firstOrNull() == "adb") it.drop(1) else it }
        if (tokens.firstOrNull() == "bugreport") {
            runBugreport(target, tokens.getOrNull(1))
            return
        }
        val args = AdbRunner.buildArgs(line, target)
        if (args == null) {
            toast("명령을 입력하세요")
            return
        }
        if (DANGER.containsMatchIn(line)) {
            AlertDialog.Builder(this)
                .setTitle("실행 확인")
                .setMessage("되돌리기 어려울 수 있는 명령입니다.\n\nadb ${args.joinToString(" ")}")
                .setPositiveButton("실행") { _, _ -> execute(args) }
                .setNegativeButton("취소", null)
                .show()
        } else {
            execute(args)
        }
    }

    /**
     * `adb bugreport x.zip` 를 그대로 돌리면 앱 전용 폴더(files/)에 저장돼 사용자가 못 꺼내고,
     * 수 분 걸려서 기본 시간 제한에도 걸린다. 그래서 기기 쪽에서 `bugreportz` 로 만든 뒤
     * shell 권한으로 /sdcard/Download 에 복사한다.
     */
    private fun runBugreport(target: String, requested: String?) {
        var name = requested?.substringAfterLast('/')?.takeIf { it.isNotBlank() }
            ?: "bugreport-${java.text.SimpleDateFormat("yyyyMMdd-HHmmss", java.util.Locale.US).format(java.util.Date())}.zip"
        if (!name.endsWith(".zip")) name += ".zip"
        val dest = "/sdcard/Download/$name"
        appendOutput("\n$ adb bugreport → $dest\n(생성에 1~5분 걸립니다. 기다려 주세요)\n")
        worker.execute {
            val gen = AdbRunner.run(this, listOf("-s", target, "shell", "bugreportz"), timeoutMs = 15 * 60_000L)
            val path = Regex("OK:(\\S+)").find(gen)?.groupValues?.get(1)
            val result = if (path == null) {
                gen + "[실패] 버그리포트 경로를 받지 못했습니다.\n"
            } else {
                val cp = AdbRunner.run(this, listOf("-s", target, "shell", "cp", path, dest))
                gen + (if (cp.startsWith("(출력 없음, exit=0")) "" else cp) + "저장 위치: $dest  (내 파일 > 다운로드)\n"
            }
            ui.post { appendOutput(result) }
        }
    }

    private fun execute(args: List<String>, shown: String = args.joinToString(" ")) {
        appendOutput("\n$ adb $shown\n")
        worker.execute {
            val timeout = if (args.any { it in LONG_COMMANDS }) LONG_TIMEOUT_MS else 60_000L
            val result = AdbRunner.run(this, args, timeout)
            ui.post { appendOutput(result) }
        }
    }

    private fun appendOutput(text: String) {
        val merged = outputTv.text.toString() + text
        outputTv.text = if (merged.length > MAX_OUTPUT_CHARS) merged.takeLast(MAX_OUTPUT_CHARS) else merged
        // 맨 아래로
        (outputTv.parent as? ScrollView)?.post { (outputTv.parent as ScrollView).fullScroll(ScrollView.FOCUS_DOWN) }
    }

    // ── 빠른 버튼 ────────────────────────────────────

    private fun quickEntries(): List<Pair<String, String>> {
        val raw = prefs.getString(K_QUICK, DEFAULT_QUICK) ?: DEFAULT_QUICK
        return raw.lines().mapNotNull { line ->
            val idx = line.indexOf('|')
            if (idx <= 0) null
            else {
                val label = line.substring(0, idx).trim()
                val cmd = line.substring(idx + 1).trim()
                if (label.isEmpty() || cmd.isEmpty()) null else label to cmd
            }
        }
    }

    private fun renderQuickButtons() {
        quickBox.removeAllViews()
        val entries = quickEntries()
        if (entries.isEmpty()) {
            quickBox.addView(TextView(this).apply { text = "빠른 버튼이 없습니다. '빠른 버튼 편집'으로 추가하세요." })
            return
        }
        entries.chunked(2).forEach { pair ->
            quickBox.addView(row(*pair.map { (label, cmd) ->
                button(label) { runLine(cmd) }
            }.toTypedArray()))
        }
    }

    private fun editQuickButtons() {
        val et = EditText(this).apply {
            setText(prefs.getString(K_QUICK, DEFAULT_QUICK) ?: DEFAULT_QUICK)
            hint = "한 줄에 하나씩: 라벨|명령\n예) 로그|logcat -d -t 100"
            minLines = 6
            typeface = Typeface.MONOSPACE
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            gravity = Gravity.TOP
        }
        AlertDialog.Builder(this)
            .setTitle("빠른 버튼 편집")
            .setView(et.also { it.setPadding(dp(16), dp(8), dp(16), dp(8)) })
            .setPositiveButton("저장") { _, _ ->
                prefs.edit().putString(K_QUICK, et.text.toString()).apply()
                renderQuickButtons()
            }
            .setNeutralButton("기본값") { _, _ ->
                prefs.edit().putString(K_QUICK, DEFAULT_QUICK).apply()
                renderQuickButtons()
            }
            .setNegativeButton("취소", null)
            .show()
    }

    // ── UI 헬퍼 ──────────────────────────────────────

    private fun parsePort(s: String): Int? {
        val p = s.trim().toIntOrNull() ?: return null
        return if (p in 1..65535) p else null
    }

    private fun toast(msg: String) = Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()

    private fun section(title: String): TextView = TextView(this).apply {
        text = title
        textSize = 15f
        setTypeface(typeface, Typeface.BOLD)
        setPadding(0, dp(18), 0, dp(6))
    }

    private fun numberField(hint: String, value: String): EditText = EditText(this).apply {
        this.hint = hint
        setText(value)
        inputType = InputType.TYPE_CLASS_NUMBER
        setSingleLine(true)
    }

    private fun button(label: String, onClick: () -> Unit): Button = Button(this).apply {
        text = label
        isAllCaps = false
        setOnClickListener { onClick() }
    }

    private fun row(vararg views: android.view.View): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        views.forEach { v ->
            addView(v, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                setMargins(dp(2), dp(2), dp(2), dp(2))
            })
        }
    }
}
