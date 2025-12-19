# NAO Voice-Controlled Robot

[简体中文](readme.zh.md)

A voice-controlled project for the NAO humanoid robot. NAO listens through its onboard microphone, walks using its forward sonar sensors and camera, recognizes objects through its camera, and reports results through its speaker. With DeepSeek configured, it can also answer spoken questions.

## Connect to NAO and launch the assistant

1. On a computer that can reach the robot, install the NAOqi Python SDK compatible with its firmware and confirm that the interpreter can import `naoqi`. Voice control needs NumPy, SpeechRecognition, and access to the Google speech recognition service.
2. Open a terminal in the repository root and set the robot address. Replace the example IP with your robot’s address.

   ```bash
   export NAO_HOST=192.0.2.10
   export NAO_PORT=9559
   python -m coursework.main --debug
   python -m coursework.main
   ```

3. Wait for “声控已就绪” (voice control ready), then say “开始自主行走” (start autonomous walking) or “开始演示” (start the demo). The debug command checks NAOqi services and exits before the assistant starts.

## Give NAO a command

The microphone is configured for Mandarin speech recognition. The English aliases below can be typed in `--text` mode.

| Spoken command / keyboard alias | NAO’s action |
| --- | --- |
| 开始自主行走 / `autowalk` | Walk straight or turn in place based on the two forward sonar readings for up to 10 seconds. Check the intended path with the camera before each short move. |
| 小纳 | Stop, cancel the current task, and turn toward the caller. |
| 停止 / `stop` | Stop moving and cancel remaining steps. Voice cancellation takes effect after speech recognition returns. |
| 前进、左转、右转 / `forward`, `left`, `right` | Perform one short movement. |
| 识别物体 / `look` | Capture a camera frame, run MobileNet-SSD locally, and report what was detected. |
| 开始演示 / `demo` | Walk forward, look, turn left, look again, and report the results. |
| 先前进，然后左转，再识别物体 / `forward then left then look` | Run a sequence of up to six actions. |
| A general question | Answer with DeepSeek when configured. |

## Get NAO’s attention

Say “小纳” (Xiǎonà) by default. Once speech recognition returns, NAO stops and cancels the remaining steps. It uses the direction sampled by `ALSoundLocalization` near the start of the utterance to face the speaker. It turns its head within 60° of its body’s heading and turns its body in short, obstacle-checked increments for larger angles. If the direction is unknown or the path is blocked, NAO stays stopped and tells you. Typing the wake word stops NAO without an acoustic direction. Set a different name with `--wake-word` or `NAO_WAKE_WORD`.

## Walking and obstacle detection

Both the sonar and camera checks must pass before each short move. The robot stops if either forward sonar sensor reads 0.45 m or less. The camera checks whether a MobileNet-SSD detection overlaps the lower part of the intended travel corridor. Invalid sensor readings, a missing fresh camera frame, or a failed visual check cancel the remaining actions. The robot keeps polling sonar and foot bumpers during motion and reports contact when a bumper activates.

The camera does not measure distance and can miss objects outside the model's training categories. Supervise the robot during operation.

## Configure object recognition and conversation

- **Object recognition.** Install OpenCV 4.x and put `deploy.prototxt` and `mobilenet_iter_73000.caffemodel` in `.models/` at the repository root, or set absolute paths with `NAO_OBJECT_CONFIG` and `NAO_OBJECT_WEIGHTS`. The model covers 20 Pascal VOC classes. Run `python -m coursework.objects <image-path>` to test recognition without connecting to NAO. [MobileNet-SSD model files](https://github.com/chuanqi305/MobileNet-SSD)
- **Voice conversation.** Install requests and set `DEEPSEEK_API_KEY`. The default model is `deepseek-v4-flash`. You can override it with `DEEPSEEK_MODEL`. DeepSeek receives the transcribed question and the last four conversation turns. Movement and object recognition both require the vision model and can run without the DeepSeek key.

## Try without a robot

```bash
python -m coursework.main --simulate --text
```

Type `autowalk then look` to see the simulated actions and a sample recognition result. With PyAudio installed, omit `--text` to use your computer microphone. On a connected robot, use `--text` without `--simulate` to type commands and hear replies through NAO’s speaker.

## Requirements and configuration

Robot features require a NAOqi Python SDK compatible with the robot firmware. The original course used the Python 2.7 SDK. Check that your interpreter can import `naoqi` before connecting. The local microphone demo, cloud API clients, and UDP log receiver can run independently. Choose package versions compatible with your interpreter.

| Feature | Dependencies |
| --- | --- |
| Robot motion, sound localization, sonar, UDP and FTP exercises | NAOqi SDK for robot access. UDP log reception alone uses the Python standard library. |
| Sonar mapping and robot audio recording | NumPy |
| Camera preview, vision navigation and object recognition | NumPy and OpenCV 4.x (`opencv-python<5`) |
| Robot voice chat and voice-triggered face detection | NumPy, SpeechRecognition and requests. Face mode also requires Pillow. |
| Local microphone wake-word demo | SpeechRecognition and PyAudio |
| Face detection on a local image | requests |

Set `NAO_HOST` and `NAO_PORT` to connect to the robot. The defaults are the loopback address and port `9559`. Set `NAO_BROKER_BIND` to change the callback bind address, which defaults to all interfaces. The FTP exercises read credentials from `NAO_FTP_USER` and `NAO_FTP_PASSWORD`. For the separate Face++ exercises, set `FACEPP_API_KEY` and `FACEPP_API_SECRET`.

## Debug mode

```bash
NAO_HOST=192.0.2.10 NAO_PORT=9559 python -m coursework.main --debug
```

Replace the example address with your robot’s address. Setting `NAO_DEBUG=1` selects the same mode. Debug mode reads `NAO_HOST` and `NAO_PORT`, checks the NAOqi services, and exits. The default connectivity check needs no microphone, DeepSeek key, or FTP credentials. Pass `--walk` to run a movement test. The optional `--ftp-list` and `--photo-output <path>` checks also require `NAO_FTP_USER` and `NAO_FTP_PASSWORD`.

## Diagnostic tools and coursework examples

| Command | Function |
| --- | --- |
| `python -m coursework.main --debug` | Check NAOqi services, with optional movement, FTP listing, and photo download. |
| `python -m coursework.motion head` | Test head movement. Use `--help` for posture, stiffness, choreography, and other examples. |
| `python -m coursework.telemetry sonar --watch` | Read sonar continuously. Use `send` or `receive` for UDP status sharing, and sonar's `--peer` to announce readings on another robot. |
| `python -m coursework.sound direction` | Estimate sound direction and distance. Use `tracking` to follow sound sources with the robot's head. |
| `python -m coursework.mapping` | Run sonar navigation and save probability and occupancy maps. |
| `python -m coursework.vision_navigation` | Run camera and sonar navigation. Press `q` in the video window to exit. |
| `python -m coursework.media preview` | Preview the camera. Use `capture` to take a photo or `download <local-path>` to retrieve it. |
| `python -m coursework.audio record --output recording.wav` | Measure audio levels and save a WAV file. Use `chat` for voice chat or `face` for voice-triggered face detection. |
| `python -m coursework.microphone --wake-word 你好机器人` | Run the local microphone wake-word and command demo. |
| `python -m coursework.cloud <image-path>` | Send a local image to Face++ and print the detection result. |

UDP defaults to port `9999`. Use `--destination` for the sender and `--bind` for the receiver. Set the robot's capture directory with `NAO_CAMERA_DIRECTORY`. FTP downloads default to `/recordings/cameras`. To choose a remote file, use `media download --remote`. For `python -m coursework.main --debug --photo-output`, set the FTP directory with `NAO_FTP_CAMERA_DIRECTORY`.

Voice recognition sends audio to Google. Chat sends transcribed text and conversation context to DeepSeek. The separate Face++ voice mode sends a camera frame when triggered. Use a clear area for movement, obstacle avoidance, and navigation exercises.

## Verification status

Local object recognition was checked on real images. Movement and stop handling, UDP communication, and DeepSeek request construction were checked offline. Physical robot operation and live DeepSeek API calls have yet to be verified.

## Authors

[Mryan2005](https://github.com/Mryan2005) · [zeak-sak](https://github.com/zeak-sak) · [ShadowCat3133](https://github.com/ShadowCat3133)

## License

This project is licensed under the [MIT License](LICENSE).
