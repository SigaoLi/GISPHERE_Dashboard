# 全球 GIS 学术岗位市场分析面板

基于 Streamlit 构建的数据可视化系统，用于多维度展示和分析全球 GIS (地理信息系统) 及相关学术领域的岗位市场数据。

## 功能特点

系统提供十余种可视化组件，全面解析岗位分布与特征趋势：

- 📊 **关键指标**: 直观呈现收录岗位总数、覆盖国家/地区、覆盖高校数量以及平均提前天数
- 📈 **岗位类型趋势**: 按截止日期追踪不同类型岗位的数量变化（Time Series）
- 📅 **数据采集日历**: 可视化每日入库岗位数量分布情况（Calendar Heatmap）
- 🗺️ **全球地理分布**: 基于世界地图展示各国的岗位数、高校数量及提前期表现（Choropleth Map）
- 🔀 **维度关联分析**: 分析岗位类型与具体学科方向之间的流向关系与占比（Sankey Diagram）
- 🌐 **层级结构分析**: 探索 "国家-高校-岗位类型" 的层级组成结构（Sunburst Chart）
- 🎯 **国家画像对比**: 对比不同国家在获取岗位量、高校覆盖、方向多样性等多维度的表现（Radar Chart）
- 📦 **提前天数分布**: 展示不同维度（国家或岗位类型）信息发布提前期的各项统计差异（Box Plot）
- ☁️ **研究方向词云**: 提取并呈现高频研究词汇，洞察主流发展方向（Direction Wordcloud）
- 🏷️ **学科标签词云**: 分析岗位关联的交叉学科及细分标签分布（Label Wordcloud）

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置文件

确保以下文件位于项目根目录 `Dashboard` 中：

- **credentials.json**: Google API 密钥文件（用于访问 Google Sheets 拉取补充数据）
- **sql_credentials.txt**: MySQL 数据库连接配置信息

`sql_credentials.txt` 格式示例：

```ini
[MySQL]
host = your_host
port = 3306
user = your_username
password = your_password
database = GISource
```

### 3. 运行服务

```bash
streamlit run Dashboard.py
```

服务启动后，系统会自动调起默认浏览器访问 `http://localhost:8501`。

## 数据说明

系统通过自动融合多个数据源生成全面视图：

### 1. 核心数据源 (MySQL `GISource` 数据表)
基于数据库自动采集维护的岗位记录：
- Date: 入库时间
- Description: 岗位详细描述，包含内部提取的 URL(链接) 及 Deadline(截点) 等
- Country_CN / Country_EN: 国家中英名
- Job_CN / Job_EN: 岗位职级类型
- University_CN / University_EN: 院校中英名

### 2. 补充数据源 (Google Sheet `"Filled"` 工作表)
由团队校对和附加的标签系统：
- Source: 来源 URL（与数据库描述提取一致，用于合并连接）
- Deadline: 申请截止日期
- Direction: 用户或团队人工细化的研究方向
- WX_Label系列: 自定义学科分类标签簇
- 学科分类组: Physical_Geo, Human_Geo, Urban, GIS, RS, GNSS (布尔字段)

### 数据合并与清洗算法

- **复合主键连接**：从 MySQL 提取 URL 和 Deadline，并结合 Sheet 原始 Source 和 Deadline 进行唯一匹配（Inner Join）。
- **时效性处理**：**提前天数** (Lead Time) = Deadline - 入库时间。针对不明确的模糊描述如 "Soon"，将默认赋值为入库日期后推 30 天。
- **状态过滤**：系统自动剔除在数据库内被标记为 `IS_Deleted = 1` 的无效数据。

## 使用说明

### 交互控制台（侧边栏）

- **时间范围筛选**: 可动态截取观察周期。支持 "最近 30 天"、"最近 90 天"、"最近 180 天"、"最近 365 天"、"今年"、"去年" 及 "全部数据"。
- 控制台调整后，系统将重新过滤并拉取相应的数据切片，图表表现随之即时变动。

## 常见问题

**Q: 首次运行弹出了 Google 网页需要授权？**  
A: 正常情况。拉取 Sheet 数据采用 OAuth2.0 机制，需要初次操作者的 Google 用户授权。成功后项目目录自动生成 `token.pickle`，后续运行无需再次扫码授权。

**Q: 出现 Token 过期或类似 Sheet 读取错误？**  
A: 删除项目下的 `token.pickle` 后重新启动命令，重新走一遍授权流程即可。

**Q: 8501 端口被占用怎么办？**  
A: 启动时带上指定端口参数，例如 `streamlit run Dashboard.py --server.port 8080`。

**Q: 为什么部分图表显示为空或 "暂无数据"？**  
A: 需要确保数据源中存在相应的匹配列和合法的字段值。例如 "提前天数分布" 依赖于有效合规的 Deadline 数据（标准日期格式或 "Soon"）。

## 技术栈

- **Web 与视图框架**: Streamlit >= 1.28.0
- **数据处理引擎**: Pandas >= 2.0.0, Numpy
- **可视化图表库**: Plotly >= 5.17.0, WordCloud, Matplotlib
- **数据库及通信**: MySQL Connector Python >= 8.0.33, Google API Python Client (Google Sheets API v4)

## 维护建议

- 检查当前依赖是否需要更新: `pip list --outdated`
- 批量升级当前依赖: `pip install --upgrade -r requirements.txt`
- 注意信息安全: `credentials.json` 与 `sql_credentials.txt` 勿随主源码提交至开源 Github 等公共资源池。

---

**版本**: v2.0  
**最后更新**: 2026-03  
**团队**: GISource
