# Mochi 系统评测 · 20261130-145559-dfd92eea

日期：2026-11-30T14:55:59.971837+08:00；范围：full。模式固定为 Mock。

总结果：**通过**。

| 检查 | 结果 |
|---|---|
| fixed_local_suite | 通过 |
| python_tests | 通过 |
| python_lint | 通过 |
| python_format | 通过 |
| frontend_build | 通过 |
| frontend_tests | 通过 |
| network_restart | 通过 |
| body_network | 通过 |
| owner_network | 通过 |
| wss_network | 通过 |
| independent_services | 通过 |
| body_contract | 通过 |
| inputs_unchanged | 通过 |

| 固定合成测试集指标 | 实测 | 门槛 |
|---|---:|---:|
| routing_accuracy | 1.000 | 1.000 |
| rag_hit_at_3 | 1.000 | 0.950 |
| rag_mrr_at_3 | 1.000 | 0.800 |
| negative_abstention | 1.000 | 1.000 |
| citation_validity | 1.000 | 1.000 |

Python：521 项，失败 0，错误 0，跳过 0。
第三方警告：5，详见 pytest.log。

向量为本机哈希夹具，回答为原文摘录；上述指标不代表真实语义模型质量。

真实模型质量、真人收音/声学、浏览器文件选择器和实体 Body 均未运行。

代码指纹：`abe5c4fec872568065d510851eabf2a823e55c99b979a3a3d16238e08955c3bf`。

当前目录中的 JSON、JUnit、日志是该次运行的原始证据；失败不会改写历史运行。
