# 如何复测

在安装完成后，从仓库根目录用安装器生成的 Python 执行。以下测试使用临时数据、模拟进程或本地编译，不会登录微信、读现有密钥、启动服务或改电源设置。无需 sudo。

```sh
PY="$HOME/.local/share/wechat2dot/app/.venv/bin/python"
"$PY" -I -B tests/test_manage.py
"$PY" -I -B tests/test_callback.py
"$PY" -I -B -m wechat2dot demo
./optional/lid/build.sh --test
```

- 管理测试覆盖私有目录权限、禁止符号链接、重跑初始化、输出脱敏、回调批准、过期订阅、单接收端、代理范围、登录启动项、轮换成功及失败回滚。服务管理调用使用模拟对象。
- 网络测试在内存中验证请求字节和适配范围。默认安装会跳过兼容补丁独有的错误分支。
- 上游 demo 只运行离线引擎。合盖组件测试只验证模拟策略与本地编译。
- 独立的 Release 验收还应检查不同架构、全新目录安装、网络失败后的重试和安装冲突保护。真实连接请用本人的设备、工作区与账号，按照[手机验收](../docs/dot.md)检查最终交付。

本项目不随仓库分发真实登录状态或聊天数据。不要把真实凭据放入测试、GitHub Actions、构建产物或 Issue。
