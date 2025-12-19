# NAO 声控机器人

[English](readme.md)

这是一个以语音为入口的 NAO 机器人项目。NAO 用自己的麦克风接收指令，结合前向声呐和摄像头自主行走，用摄像头识别物体，并通过扬声器播报结果。配置 DeepSeek 后，还可以和机器人进行语音对话。

## 连接 NAO 并启动

1. 在与 NAO 连通的电脑上安装与机器人固件匹配的 NAOqi Python SDK，并确认所用解释器能导入 `naoqi`。声控需要 NumPy、SpeechRecognition 与到 Google 语音识别服务的网络连接。
2. 在仓库根目录设置机器人地址。下面以 `192.0.2.10` 为示例，运行前请换成机器人实际地址。

   ```bash
   export NAO_HOST=192.0.2.10
   export NAO_PORT=9559
   python -m coursework.main --debug
   python -m coursework.main
   ```

3. 等终端显示「声控已就绪」，对 NAO 说「开始自主行走」或「开始演示」。调试命令会先检查 NAOqi 服务并退出。

## 对机器人发出指令

| 语音指令 | NAO 的动作 |
| --- | --- |
| 开始自主行走 | 根据两侧前向声呐选择直行或原地转向，最长 10 秒。每次短程移动前用摄像头检查行进方向。 |
| 小纳 | 停下并取消当前任务，转向说话的人。 |
| 停止 / 取消 | 停止移动并取消后续步骤。语音停止在识别服务返回后生效。 |
| 前进 / 左转 / 右转 | 执行一次相应的短时移动。 |
| 识别物体 / 这是什么 | 采集一帧摄像头图像，在本机运行 MobileNet-SSD 并播报结果。 |
| 开始演示 | 前进、识别物体、左转、再识别一次，最后统一播报。 |
| 先前进，然后左转，再识别物体 | 按顺序执行自定义操作，最多六个步骤。 |
| 普通问题 | 如已配置 DeepSeek，由模型生成语音回复。 |

## 叫机器人时的行为

默认直接叫「小纳」。等语音识别返回后，NAO 会先停下并取消剩余步骤，再利用 `ALSoundLocalization` 在这段语音开头采到的方向转向你。相对身体角度在 60° 以内时只转头，超过 60° 时按声呐与视觉检查逐段转身。方向不明确、转身路径被挡住，或用键盘输入呼叫词时，NAO 会停下并提示无法定位或转向。可用 `--wake-word 小纳` 或 `NAO_WAKE_WORD` 修改呼叫词。

## 行走与障碍检测

每次移动前，声呐和视觉都需通过检查。前方任一侧声呐测距在 0.45 米或以内时停止。视觉利用 MobileNet-SSD 检测框判断物体是否占据画面下方的行进走廊。声呐数据无效、摄像头无可用新帧或视觉模型无法执行时，程序会取消后续动作。移动过程中会继续读取声呐与脚部保险杠，保险杠触发时报告实际接触。

视觉会漏检训练类别之外的物体，摄像头也无法提供真实距离。真机使用时请保持现场有人看护。

## 配置识别与对话

- **物体识别**。安装 OpenCV 4.x，将 `deploy.prototxt` 和 `mobilenet_iter_73000.caffemodel` 放到仓库根目录的 `.models/`，或用 `NAO_OBJECT_CONFIG` 与 `NAO_OBJECT_WEIGHTS` 指定绝对路径。模型覆盖 20 种 Pascal VOC 类别。可用 `python -m coursework.objects <图片路径>` 在不连接机器人的情况下测试识别。[MobileNet-SSD 模型文件](https://github.com/chuanqi305/MobileNet-SSD)
- **语音对话**。安装 requests 并设置 `DEEPSEEK_API_KEY`。默认模型为 `deepseek-v4-flash`，可通过 `DEEPSEEK_MODEL` 修改。NAO 只将转写后的问题和最近四轮对话发送给 DeepSeek。行走和识别物体无需该密钥，均需配置视觉模型。

## 无真机演示

```bash
python -m coursework.main --simulate --text
```

输入「先自主行走，然后识别物体」，终端会显示模拟动作与示例识别结果。安装 PyAudio 后可去掉 `--text`，改用电脑麦克风。连接真机时也可单独使用 `--text`，通过键盘下达指令，并由 NAO 的扬声器播报结果。

## 运行环境

NAO 设备功能依赖与机器人固件匹配的 NAOqi Python SDK。原课程使用 Python 2.7 SDK，连接机器人前请确认所用 Python 解释器能够导入 `naoqi`。本地麦克风、云 API 客户端和 UDP 日志接收可独立运行。根据所运行的实验安装对应依赖，并选择与解释器兼容的版本。

| 功能 | 依赖 |
| --- | --- |
| 基本动作、声源定位、声纳、UDP、FTP | NAOqi SDK，UDP 的纯日志接收只需标准库 |
| 声纳建图 | NumPy |
| 视频预览、视觉导航、物体识别 | NumPy、OpenCV 4.x（`opencv-python<5`） |
| 机器人录音 | NumPy |
| 语音对话或语音触发人脸检测 | NumPy、SpeechRecognition、requests，人脸模式还需 Pillow |
| 本地麦克风唤醒 | SpeechRecognition、PyAudio |
| 本地图片人脸检测 | requests |

通过环境变量设置 `NAO_HOST` 和 `NAO_PORT`，缺省值为环回地址和 `9559`。机器人连接回本机的监听地址可以用 `NAO_BROKER_BIND` 配置，缺省为所有网络接口。FTP 用户名和密码从 `NAO_FTP_USER`、`NAO_FTP_PASSWORD` 读取。单独运行 Face++ 实验时，设置 `FACEPP_API_KEY` 和 `FACEPP_API_SECRET`。

## 调试模式

```bash
NAO_HOST=192.0.2.10 NAO_PORT=9559 python -m coursework.main --debug
```

将示例地址换成机器人地址。也可设置 `NAO_DEBUG=1` 进入同一模式。调试会读取 `NAO_HOST` 和 `NAO_PORT`，检查 NAOqi 服务后退出。默认只检查连接，无需麦克风、DeepSeek 密钥或 FTP 凭据。只有加上 `--walk` 才会试走。可用 `--ftp-list` 或 `--photo-output <路径>` 检查 FTP 与拍照，这两项还需要设置 `NAO_FTP_USER` 和 `NAO_FTP_PASSWORD`。

## 调试工具与课程示例

| 模块 | 示例命令与功能 |
| --- | --- |
| `checkup` | `python -m coursework.main --debug` 检查 NAOqi 服务，支持可选动作、FTP 列表和拍照下载 |
| `motion` | `python -m coursework.motion head` 执行头部动作。用 `--help` 查看基础动作、刚度、姿态、舞蹈和动作编排等子命令 |
| `telemetry` | `python -m coursework.telemetry sonar --watch` 连续读取声纳。用 `send` 或 `receive` 运行 UDP 状态实验，声纳可用 `--peer` 向另一台机器人播报 |
| `sound` | `python -m coursework.sound direction` 估计声源方向和距离，`tracking` 用头部跟踪声源 |
| `mapping` | `python -m coursework.mapping` 运行声纳导航并生成概率地图及二值地图 |
| `vision_navigation` | `python -m coursework.vision_navigation` 运行视觉与声纳融合导航，视频窗口按 `q` 退出 |
| `media` | `python -m coursework.media preview` 预览视频。用 `capture` 拍照，或用 `download <本地路径>` 下载照片 |
| `audio` | `python -m coursework.audio record --output recording.wav` 测量音量并保存 WAV。用 `chat` 进行语音对话，用 `face` 通过语音触发拍照和检测 |
| `microphone` | `python -m coursework.microphone --wake-word 你好机器人` 运行本地麦克风唤醒与指令识别示例 |
| `cloud` | `python -m coursework.cloud <图片路径>` 调用 Face++，输出该图片的检测结果 |

UDP 收发默认使用端口 `9999`。可以分别用 `--destination` 和 `--bind` 指定目标和监听地址。拍照目录可通过 `NAO_CAMERA_DIRECTORY` 设置。FTP 默认从 `/recordings/cameras` 下载，可通过 `media download --remote` 指定远程文件。`python -m coursework.main --debug --photo-output` 可用 `NAO_FTP_CAMERA_DIRECTORY` 设置远程目录。

语音模式的语音识别会向 Google 发送音频。聊天模式将转写文本发往 DeepSeek，单独运行 Face++ 人脸模式时会将触发后拍摄的一帧图片发往 Face++。机器人动作、避障和导航命令会驱动实体设备，请在空旷场地运行。

## 验证状态

已使用真实图片验证本地物体识别，并离线检查了移动与停止、UDP 收发和 DeepSeek 请求流程。真机动作和 DeepSeek 实际 API 调用尚未验证。

## 作者

[Mryan2005](https://github.com/Mryan2005) · [zeak-sak](https://github.com/zeak-sak) · [ShadowCat3133](https://github.com/ShadowCat3133)

## 许可证

本项目使用 [MIT 许可证](LICENSE)。
