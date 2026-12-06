# Self ADB (무선 디버깅 셀프 연결 앱)

폰 안에서 `adb -s 127.0.0.1:<포트>` 로 자기 자신에게 연결해서 명령을 실행하는 앱.
루팅 불필요, Android 11 이상의 **무선 디버깅** 사용.

## 기능
- **IP·포트 저장/연결/해제**: 기본 주소 `127.0.0.1:포트`, IP와 포트 모두 앱에서 수정 (IPv6는 자동으로 `[..]` 처리).
- **페어링**: 무선 디버깅 '페어링 코드로 기기 페어링'의 포트와 6자리 코드 입력 (최초 1회).
- **빠른 버튼**: 기본 5개 제공, '빠른 버튼 편집'에서 `라벨|명령` 형식으로 추가/수정.
- **수동 명령**: `adb` 생략 가능. `rm -f /sdcard/a.txt` 처럼 입력하면 `adb shell rm ...` 으로 실행.
  `devices`, `logcat -d`, `reboot` 등 adb 최상위 명령은 그대로 실행.
- **APK 선택**: 파일 선택기로 APK를 하나 또는 여러 개(분할 APK: base + split_config...) 고르면 앱 캐시로 복사한 뒤 명령칸에 `install -r` 또는 `install-multiple -r` 을 채워 준다. `.apks`/`.xapk` 묶음은 안의 APK를 자동으로 꺼낸다. 설치/전송 명령은 시간 제한 10분.
- `rm`, `reboot`, `dd`, `uninstall`, `pm clear` 등은 실행 전 확인창.

## 사용 순서
1. 설정 > 개발자 옵션 > **무선 디버깅** 켜기
2. '페어링 코드로 기기 페어링' 화면의 **페어링 포트 / 코드** 를 앱 2번 칸에 입력 → 페어링
3. 무선 디버깅 메인 화면의 **IP 주소 및 포트** 중 포트를 앱 1번 칸에 입력 → 포트 저장 → 연결
4. 빠른 버튼 또는 수동 명령 사용

포트는 무선 디버깅을 껐다 켜면 바뀐다. 그때마다 1번 칸만 다시 입력하면 된다.

## 빌드
```
./gradlew :app:assembleDebug
```
결과: `app/build/outputs/apk/debug/app-debug.apk`

## adb 바이너리 (포함됨)
`app/src/main/jniLibs/arm64-v8a/` 에 Termux `android-tools` 패키지의 arm64 adb(`libadb.so`)와
의존 라이브러리(`libtx_*.so`: abseil, protobuf, brotli, zstd, lz4, zlib, fmt, libc++)가 들어 있다.

- 다시 만들 때: `python3 tools/bundle_adb.py <작업폴더> app/src/main/jniLibs/arm64-v8a`
  (작업폴더에 Termux `Packages` 인덱스가 있어야 함, `patchelf` 필요)
- 스크립트가 라이브러리 이름을 `libtx_*.so` 로 바꾸고 RUNPATH 를 지운다.
  앱은 실행 시 `LD_LIBRARY_PATH=nativeLibraryDir` 를 넘긴다.
- 라이선스: adb(AOSP, Apache-2.0), abseil(Apache-2.0), protobuf(BSD-3), brotli/zstd/lz4/fmt(MIT/BSD),
  zlib(zlib), libc++(Apache-2.0 with LLVM exception).
- arm64 기기 전용이다.

## 알려진 제한
- 앱이 죽으면 adb 서버도 같이 죽을 수 있다. 다시 열고 '연결'을 누르면 된다.
- 기기 한 대(자기 자신)만 대상으로 한다.
- 실제 기기 테스트는 이 빌드 환경에서 하지 못했다 (APK 컴파일까지만 확인).
