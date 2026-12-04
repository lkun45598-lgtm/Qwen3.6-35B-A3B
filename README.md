# Qwen3.6-35B-A3B API 部署

使用 **vLLM 0.19.0 + 双卡 BF16** 部署 [Qwen/Qwen3.6-35B-A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B)，提供 OpenAI 兼容 API，供程序和 benchmark Agent 调用。

包含安装、ModelScope 断点下载、权重结构校验、tmux 启停、Docker 桥接访问，以及 API 和可选 Agent 验证脚本。模型有约 35B 总参数；A3B 表示激活参数量，不能按 3B 模型估算显存。

仓库只保存代码、配置示例和依赖版本。权重、API key、虚拟环境、缓存、日志及实验产物均不上传。现有 MIT 许可证用于本仓库代码；模型权重的使用条款以官方模型仓库为准。

## 已验证配置

原始部署于 2026-12-04 在 Linux x86_64、两张 A100 80GB 上验证：

| 项目 | 配置 |
|---|---|
| Python / vLLM | 3.10 / 0.19.0 |
| PyTorch / CUDA | 2.10.0+cu128 / 12.8 |
| 精度 / 并行 | BF16 / tensor parallel 2 |
| 上下文 | 262144 tokens，含输入和输出 |
| 活跃请求数 | 2 |
| 每卡显存预算 | 65% |
| 启动前空闲检查 | 每卡至少 57344 MiB |
| 执行模式 | eager、仅文本、启用工具调用 |

实测包含鉴权、回答、SSE、工具结果续接、双请求、200050-token 输入，以及 OpenHands 1.64.1 的终端执行与会话续跑。长输入样例耗时 18.63 秒，正确返回校验内容；这是单次合成检查，不是吞吐基准或科学 benchmark 成绩。

## 环境要求

- Linux x86_64、可运行 CUDA 12.8 的 NVIDIA 驱动、两张有足够空闲显存的 GPU。已验证驱动为 570.211.01。
- `uv`、`tmux`、`curl`、`flock`、`nvidia-smi`。
- 默认启用 Docker 桥接访问，需要已运行的 Docker 和 systemd 的 `systemd-socket-activate` / `systemd-socket-proxyd`。
- 原始权重约 71.9 GB，另需虚拟环境和缓存空间。

`requirements.lock.txt` 保存实测环境的依赖版本。安装使用独立 `.venv`，不会升级其他项目环境。

## 部署

```bash
git clone https://github.com/lkun45598-lgtm/Qwen3.6-35B-A3B.git
cd Qwen3.6-35B-A3B
cp config.env.example config.env
# 编辑 config.env，核对 GPU_DEVICES 和各卡空闲显存。
mkdir -p logs
tmux new-session -d -s qwen36-deploy \
  'bash scripts/deploy.sh > logs/deploy.log 2>&1'
tail -f logs/deploy.log
```

脚本以当前仓库目录为部署根目录，不依赖原服务器路径。`GPU_DEVICES` 可填写两张卡的数字编号，或逗号分隔的 UUID；启动时将 UUID 转换成当前数字编号，以适配 vLLM 0.19.0。

Shell 与 Python 脚本都以 `config.env` 中的同名配置优先，再使用环境变量和默认值。

安装脚本在本机生成 `api.key`，权限为 `0600`，保留已有的非空密钥。不要提交 `config.env` 或 `api.key`。

一键流程依次执行：安装依赖、下载及校验、启动服务、启动 Docker relay、API 检查、长输入检查。默认不执行需要其他仓库的原生 Agent 验证。

### 分步操作

```bash
bash scripts/install.sh
bash scripts/resume_download.sh
bash scripts/finish_deploy.sh
```

下载来自官方 Qwen 的 ModelScope 仓库。脚本保留完整文件和 range 检查点，对已观察到的临时 DNS/连接错误最多恢复 12 次，每次间隔 30 秒；其他错误会停止。校验内容包含所有 safetensors 分片的文件长度、header 数据范围、索引张量覆盖和必要配置文件。

`logs/install.exit`、`logs/download.exit`、`logs/finish_deploy.exit` 为对应任务的退出码。`logs/download_report.json` 记录权重检查结果。文件存在不等于成功，需要同时检查退出码和报告。

## API 调用

默认地址：

| 调用位置 | Base URL |
|---|---|
| 同机程序 | `http://127.0.0.1:8001/v1` |
| benchmark Docker 容器 | `http://172.17.0.1:18001/v1`，以 `docker-bridge.ip` 的实际地址为准 |

模型名固定为 `Qwen3.6-35B-A3B`。服务默认监听 loopback；Docker relay 仅绑定 Docker bridge 地址。

在部署目录执行：

```python
from pathlib import Path
from openai import OpenAI

client = OpenAI(
    base_url='http://127.0.0.1:8001/v1',
    api_key=Path('api.key').read_text().strip(),
)
response = client.chat.completions.create(
    model='Qwen3.6-35B-A3B',
    messages=[{'role': 'user', 'content': '写一个计算数组均值的 Python 函数。'}],
    max_tokens=4096,
)
print(response.choices[0].message.content)
```

模型默认开启 thinking。如需对单次请求关闭，添加：

```python
extra_body={'chat_template_kwargs': {'enable_thinking': False}}
```

比较 benchmark 结果时应记录 thinking、采样参数、上下文和输出预算。

从另一台机器调用时，可通过 SSH 隧道访问：

```bash
ssh -N -L 18001:127.0.0.1:8001 -p YOUR_SSH_PORT USER@YOUR_SERVER
```

此时客户端使用 `http://127.0.0.1:18001/v1`，认证仍使用该部署的 API key。

## 启停与验证

```bash
bash scripts/start.sh
bash scripts/start_relay.sh
tail -f logs/server.log

# 只中断本模型的 tmux 服务。
bash scripts/stop.sh

.venv/bin/python scripts/smoke_test.py
.venv/bin/python scripts/long_context_test.py
```

模型会话为 `qwen36-35b`，relay 会话为 `qwen36-relay`。默认 65% 显存预算不等于独占 GPU，也不隔离其他进程的算力竞争。首次推理内核编译可能比后续启动慢。

relay 启动后会实际检查 bridge 地址的鉴权请求。若已有同名 relay 的端口配置不同或无法核实，脚本会停止并要求检查该会话，避免静默复用旧转发。

长输入脚本发送约 20 万 token；若刻意减小 `MAX_MODEL_LEN`，将 `RUN_LONG_CONTEXT_CHECK=0`，不要用不匹配的验收请求。

## 可选 benchmark 接入

`run_benchmark.py` 和 `native_agent_test.py` 依赖已有的 Scientific-agent-benchmark checkout 及其 Python 环境；该 benchmark 本体不包含在本仓库中。它们针对已验证的角色配置接口，不能保证其他版本接口兼容。

在 `config.env` 配置本机实际路径和 case image：

```bash
RUN_BENCHMARK_CHECKS=1
BENCHMARK_REPO=/path/to/Scientific-agent-benchmark
BENCHMARK_PYTHON=/path/to/benchmark-env/bin/python
BENCHMARK_CASE_IMAGE=your-existing-case-image:tag
```

API 运行后，可在部署目录执行：

```bash
source config.env
export BENCHMARK_REPO BENCHMARK_CASE_IMAGE
"$BENCHMARK_PYTHON" scripts/run_benchmark.py --help
"$BENCHMARK_PYTHON" scripts/native_agent_test.py
```

启动器只在当前 Python 进程中设置 `BUILDER_PROVIDER`、`BUILDER_BASE_URL`、`BUILDER_API_KEY`、`BUILDER_MODEL` 等角色参数，保留共享 `.env` 和 Analyzer 配置。需要这一点的原因是 benchmark 的配置加载可能覆盖 shell 环境变量。

原生验收调用现行 Gateway、OpenHands 镜像和 round driver，验证终端写文件及同一会话续跑。产物写入 benchmark 的 `outputs/audits/`，结束后清理仅由本次验收创建的容器。这不是完整科学实验。

## 文件说明

- `scripts/config.sh`、`settings.py`：读取本地配置与路径。
- `install.sh`、`download.py`、`resume_download.sh`：环境、权重和断点恢复。
- `serve.sh`、`start.sh`、`stop.sh`、`start_relay.sh`：服务与 Docker 访问。
- `deploy.sh`、`finish_deploy.sh`：部署编排和验收顺序。
- `smoke_test.py`、`long_context_test.py`：API 与长输入检查。
- `run_benchmark.py`、`native_agent_test.py`：可选 benchmark 接入。
- `requirements.lock.txt`：实测依赖版本；`LICENSE`：本仓库代码许可证。
