# LiveTabSubs

[English](README.md) | **한국어**

<h1 align="center"><a href="https://github.com/Tinaa-is-surrender/LiveTabSubs/releases/latest/download/LiveTabSubs.zip">⬇ DOWNLOAD ⬇</a></h1>

브라우저 탭에서 나오는 소리를 내 PC에서 알아듣고 번역 자막으로 보여 주는 확장 프로그램입니다.
자막 언어는 영어, 한국어, 일본어, 중국어(간체) 중에서 고릅니다. 화면은 영어로 되어 있습니다. 소리와 번역문은 인터넷으로 보내지 않습니다.

[MIT 라이선스](LICENSE)로 공개한 무료 오픈소스입니다. 상업적 이용을 포함해 누구나 자유롭게 쓰고, 고치고, 나눌 수 있습니다.
내려받는 모델에는 각각의 라이선스가 따로 있습니다([아래 참고](#라이선스)).

## 필요한 것

| | |
|---|---|
| 운영체제 | Windows 10/11 64비트 (Windows 11에서만 시험했습니다) |
| 그래픽카드 | **NVIDIA GTX 16 시리즈 / RTX 이상**, VRAM 8GB 권장. 6GB에서는 일부 기능이 꺼질 수 있습니다. AMD·Intel GPU와 GTX 10 시리즈 이하는 지원하지 않습니다 |
| 메모리(RAM) | 16GB 이상. 음성 인식을 CPU로 돌리면 이 프로그램만 약 8GB를 더 써서 32GB를 권장합니다 |
| 디스크 | 약 16GB (부품 7GB + 기본 모델 7GB + 여유) |
| 브라우저 | Chrome, Edge, Brave |

RTX 4060 Ti 8GB, Ryzen 7 9800X3D 한 대에서만 시험했습니다. 다른 GPU에서의 결과를 알려 주시면 도움이 됩니다.

## 설치

1. **[`LiveTabSubs.zip`을 받아](https://github.com/Tinaa-is-surrender/LiveTabSubs/releases/latest/download/LiveTabSubs.zip) 원하는 곳에 풉니다.** 푼 폴더가 그대로 설치 위치가 되며 약 16GB가 필요합니다.
2. **`install.bat`을 실행합니다.** 필요한 Python과 부품을 이 폴더 안에 받고 GPU를 확인합니다. 관리자 권한은 필요 없습니다.
3. **확장 프로그램을 넣습니다.** `chrome://extensions`(Edge는 `edge://extensions`)에서 `개발자 모드`를 켜고, `압축해제된 확장 프로그램을 로드`를 눌러 `chrome-extension` 폴더를 고릅니다.
4. **자동으로 열리는 설정 탭에서 모듈을 받습니다.** `Speech recognition`(음성 인식, 필수)과 `Translation`(번역)을 받아 고르고, `Subtitle language`(자막 언어)를 확인한 뒤 `Save`를 누릅니다. `Vocal separation`(보컬 분리)과 `Sound detection`(소리 구분)도 함께 쓰는 것을 추천합니다.
5. 영상이 나오는 탭에서 **확장 아이콘 → Off 버튼**을 눌러 On으로 바꿉니다. 처음에는 모델을 올리느라 몇 초 걸립니다.

### 업데이트

브라우저를 닫고 `update.bat`을 실행한 뒤, 브라우저를 다시 엽니다. 새 버전이 있으면 받아서 바꿔 주고, 받아 둔 모델과 설정은 그대로 둡니다.
확장 프로그램 페이지에 예전 버전이 보이면 그 페이지에서 새로고침을 한 번 눌러 주세요.

폴더를 옮겼다면 `install.bat`을 다시 실행하고, 확장 프로그램도 새 위치의 `chrome-extension` 폴더로 다시 넣어 주세요.

### 제거

`uninstall.bat`을 실행하고, 브라우저에서 확장 프로그램을 제거한 뒤, 폴더를 삭제하면 모두 지워집니다.
로그 파일 저장을 켰다면 바탕화면이나 직접 고른 폴더의 `LiveTabSubs 날짜.txt`는 따로 지워야 합니다.

## 개인정보와 통신

- 소리, 인식한 문장, 번역문은 PC 밖으로 보내지 않습니다. 음성 인식과 번역을 하는 프로그램은 인터넷과 통신하지 않습니다.
- 인터넷은 세 경우에만 씁니다.
  - `install.bat` 실행: nuget.org(Python), PyPI·pytorch.org·pypi.nvidia.com(부품)
  - 설정에서 모듈의 `Download`를 누를 때: Hugging Face(모델), GitHub(번역 실행 파일)
  - `update.bat` 실행: GitHub(새 버전 확인과 내려받기)
- 페이지에서는 게임 이름, 제목, 채널명만 읽어 번역 문맥으로 씁니다.
- 로그 파일은 기본으로 만들지 않습니다. Developer mode에서 직접 켜면 들은 말과 번역문이 그대로 저장되니 다른 사람에게 줄 때 주의하세요. 저장 폴더(기본은 바탕화면)가 OneDrive로 동기화되면 로그도 함께 올라갑니다.
- 가져다 쓰는 ONNX Runtime에는 사용 통계 기능이 있어 꺼 두었습니다.

## 직접 빌드하기

Node.js 22 이상이 필요합니다.

```
cd extension
npm ci
npm run build      # 결과: extension/.output/chrome-mv3
```

도우미 시험은 저장소를 받아 `install.bat`을 실행한 뒤 `helper` 폴더에서 `python\tools\python.exe -m unittest`로 돌립니다(릴리스 zip에는 시험 파일이 없습니다).

## 라이선스

LiveTabSubs는 [Tinaa-is-surrender](https://github.com/Tinaa-is-surrender)가 만들고 [MIT 라이선스](LICENSE)로 공개합니다. 저작권과 라이선스 고지만 남기면 누구나 자유롭게 쓰고, 복사하고, 고치고, 배포하고, 팔 수 있습니다. 보증은 없습니다.

모델은 여기에 해당하지 않습니다. 이 저장소에 들어 있지 않고 사용자가 원 출처에서 직접 받으며, 라이선스도 각각 다릅니다. 특히 **PLaMo 번역 모델은 상업적으로 쓸 때 조건이 있습니다**.

| 이름 | 쓰는 곳 | 라이선스 |
|---|---|---|
| Cohere Transcribe 2.0 | 음성 인식 | Apache-2.0 |
| [PLaMo 3 Translate](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF) | 번역 | **[PLaMo 커뮤니티 라이선스](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF/blob/main/LICENSE/en)**: 개인·비상업 이용은 무료. 상업적 이용에는 사전 등록과 매출 한도 등 조건이 있으니 원문을 확인하세요. Built with PLaMo |
| HTDemucs | 보컬 분리 | MIT(Demucs 코드 저장소 기준. 모델 배포 페이지에는 표시가 없습니다) |
| AST (AudioSet) | 소리 구분 | BSD-3-Clause |
| pyannote segmentation 3.0 | 음성 감지 | MIT |
| llama.cpp | 번역 실행 | MIT |
| WXT | 확장 프로그램 틀 (빌드 결과에 일부 포함) | MIT ([고지](extension/public/THIRD_PARTY.txt)) |
| llama-cpp-python 0.3.38 | 번역 실행 (`helper/vendor/llama_cpp_py`에 파이썬 부분만 포함, `llama_cache.py`와 `_internals.py` 일부 수정) | [MIT](helper/vendor/llama_cpp_py/LICENSE.md) |
