# 文件所有权 / 分支隔离
| 窗口 | 唯一写入范围 | 分支（建议） |
|---|---|---|
| A01 | rounds/gen21-r3/mechanism/ | agy/v3-a01-mechanism |
| A02 | rounds/gen21-r3/metering/ | agy/v3-a02-metering |
| A03 | rounds/gen21-r3/validation/ | agy/v3-a03-validation |
| A04 | hardware/h00-03-r3-v2/ | agy/v3-a04-oracle |
| A05 | hardware/h00-lpm-r2-workload/ | agy/v3-a05-workload |
| A06 | integration/v3-first/；在独立集成分支合并已提交的A01–A05 | agy/v3-a06-integration |
各目录含独立 STATE.md、REPRODUCE.md、SHA256SUMS 和必要证据；不得生成空目录或空报告。A06仅可处理明确的接口适配与复现，不改写其他角色科研数据。公共文件仅由GPT更新，main由批准者合入。禁止将全量历史仓库复制提交；scratch放在工作树外或忽略目录；历史路径保持字节不变。跨分支交付使用精确commit与必要文件，不用未经批准的远端最新版本。A06不得把未审查分支直接合并main。
