# LiveTabSubs

**English** | [한국어](README.ko.md)

<h1 align="center"><a href="https://github.com/Tinaa-is-surrender/LiveTabSubs/releases/latest/download/LiveTabSubs.zip">⬇ DOWNLOAD ⬇</a></h1>

A browser extension that recognizes the sound of a browser tab on your own PC and shows it as translated subtitles.
Subtitles can be in English, Korean, Japanese or Simplified Chinese. The interface is in English. Audio and translations are never sent over the internet.

Free and open source under the [MIT License](LICENSE). Anyone may use, change and share it, including commercially.
The models you download have their own licenses ([see below](#licenses)).

## Requirements

| | |
|---|---|
| OS | Windows 10/11 64-bit (tested on Windows 11 only) |
| Graphics card | **NVIDIA GTX 16 series / RTX or newer**, 8GB VRAM recommended. With 6GB, some features may turn off. AMD and Intel GPUs and the GTX 10 series or older are not supported |
| Memory (RAM) | 16GB or more. Running speech recognition on the CPU uses about 8GB more for this program alone, so 32GB is recommended for that |
| Disk | About 16GB (7GB components + 7GB default models + spare room) |
| Browser | Chrome, Edge, Brave |

Tested on a single PC with an RTX 4060 Ti 8GB and a Ryzen 7 9800X3D. Reports from other GPUs are welcome.

## Install

1. **[Download `LiveTabSubs.zip`](https://github.com/Tinaa-is-surrender/LiveTabSubs/releases/latest/download/LiveTabSubs.zip) and extract it anywhere you like.** The extracted folder is where the program stays, and it needs about 16GB.
2. **Run `install.bat`.** It downloads Python and the other components into this folder and checks your GPU. No administrator rights are needed.
3. **Add the extension.** Open `chrome://extensions` (`edge://extensions` in Edge), turn on `Developer mode`, click `Load unpacked` and choose the `chrome-extension` folder.
4. **Download modules in the settings tab that opens by itself.** Download and select `Speech recognition` (required) and `Translation`, check `Subtitle language`, then press `Save`. `Vocal separation` and `Sound detection` are recommended too.
5. On the tab playing a video, click the **extension icon → Off button** to turn it On. The first start takes a few seconds while the models load.

### Update

Close the browser, run `update.bat`, then open the browser again. If there is a new version, it is downloaded and put in place. Your models and settings are kept.
If the extensions page still shows the old version, press the reload button there once.

If you moved the folder, run `install.bat` again and load the extension again from the `chrome-extension` folder in the new location.

### Uninstall

Run `uninstall.bat`, remove the extension from the browser and delete the folder. That removes everything.
If you turned on log files, delete the `LiveTabSubs DATE.txt` files on your Desktop or in the folder you chose separately.

## Privacy and network use

- Audio, recognized text and translations never leave your PC. The program that recognizes and translates speech does not use the internet.
- The internet is used in three cases only:
  - Running `install.bat`: nuget.org (Python), PyPI, pytorch.org and pypi.nvidia.com (components)
  - Pressing `Download` for a module in the settings: Hugging Face (models) and GitHub (translation runtime)
  - Running `update.bat`: GitHub (checking for and downloading a new version)
- From the page, only the game name, title and channel name are read, as context for the translation.
- Log files are off by default. If you turn them on in Developer mode, everything heard and translated is saved as is, so be careful when giving them to others. If the log folder (Desktop by default) is synced by OneDrive, the logs are uploaded with it.
- ONNX Runtime, a component used here, has a usage statistics feature. It is turned off.

## Build it yourself

Requires Node.js 22 or newer.

```
cd extension
npm ci
npm run build      # output: extension/.output/chrome-mv3
```

To run the helper tests, clone the repository, run `install.bat`, then run `python\tools\python.exe -m unittest` in the `helper` folder. The release zip does not include the tests.

## Licenses

LiveTabSubs is made by [Tinaa-is-surrender](https://github.com/Tinaa-is-surrender) and released under the [MIT License](LICENSE). Anyone may freely use, copy, change, distribute and sell it, as long as the copyright and license notice stays included. It comes without any warranty.

This does not cover the models. They are not in this repository: you download them from their original source, and each one has its own license. In particular, **the PLaMo translation models have conditions for commercial use**.

| Name | Used for | License |
|---|---|---|
| Cohere Transcribe 2.0 | Speech recognition | Apache-2.0 |
| [PLaMo 3 Translate](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF) | Translation | **[PLaMo Community License](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF/blob/main/LICENSE/en)**: free for personal, non-commercial use. Commercial use has conditions such as prior registration and a revenue limit, so read the original. Built with PLaMo |
| HTDemucs | Vocal separation | MIT (according to the Demucs code repository; the model page does not state a license) |
| AST (AudioSet) | Sound detection | BSD-3-Clause |
| pyannote segmentation 3.0 | Voice detection | MIT |
| llama.cpp | Runs the translation | MIT |
| WXT | Extension framework (partly included in the build) | MIT ([notice](extension/public/THIRD_PARTY.txt)) |
| llama-cpp-python 0.3.38 | Runs the translation (only the Python part, in `helper/vendor/llama_cpp_py`; `llama_cache.py` and `_internals.py` are slightly modified) | [MIT](helper/vendor/llama_cpp_py/LICENSE.md) |
