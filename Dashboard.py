"""
GISource Global GIS Academic Position Market Analysis
全球 GIS 学术岗位市场分析面板

运行方式: streamlit run Dashboard.py
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta, date
import pytz
import pickle
import os
import mysql.connector
import configparser
import warnings
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import re
import io
from wordcloud import WordCloud
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

warnings.filterwarnings('ignore')
china_tz = pytz.timezone('Asia/Shanghai')
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
SPREADSHEET_ID = '1LcfxcTCuj9ZJXXMxyFQwt-xnbAviNP8j9oDr6OG5-Go'

# ==================== 学术风格配置 ====================

FONT_FAMILY = 'Georgia, Times New Roman, serif'

ACADEMIC_COLORS = [
    '#2c5f8a', '#d4553a', '#4a9e6f', '#e8a838', '#7b6cb0',
    '#c76da2', '#45b5aa', '#d48c2f', '#8c9440', '#6882a0',
]

ACADEMIC_SEQ_SCALE = [
    [0, '#f7fbff'], [0.125, '#deebf7'], [0.25, '#c6dbef'],
    [0.375, '#9ecae1'], [0.5, '#6baed6'], [0.625, '#4292c6'],
    [0.75, '#2171b5'], [0.875, '#08519c'], [1, '#08306b'],
]

WARM_SEQ_SCALE = [
    [0, '#fff5eb'], [0.125, '#fee6ce'], [0.25, '#fdd0a2'],
    [0.375, '#fdae6b'], [0.5, '#fd8d3c'], [0.625, '#f16913'],
    [0.75, '#d94801'], [0.875, '#a63603'], [1, '#7f2704'],
]

PLOTLY_CONFIG = {
    'toImageButtonOptions': {
        'format': 'png',
        'width': 2400,
        'height': 1400,
        'scale': 3,
        'setBackground': 'white',
    },
}


BOLD_FONT = 'Arial Black, Georgia, sans-serif'

def apply_academic_style(fig, height=420):
    fig.update_layout(
        font=dict(family=BOLD_FONT, size=20, color='#000000'),
        title_text='',
        plot_bgcolor='rgba(0,0,0,0)',
        paper_bgcolor='rgba(0,0,0,0)',
        height=height,
        margin=dict(l=85, r=30, t=30, b=70),
        xaxis=dict(
            showgrid=False, linecolor='#999999', linewidth=1,
            ticks='outside', tickcolor='#999999',
            title_font=dict(size=21, family=BOLD_FONT, color='#000000'),
            tickfont=dict(size=18, family=BOLD_FONT, color='#000000'),
        ),
        yaxis=dict(
            gridcolor='#e0e0e0', gridwidth=0.8,
            linecolor='#999999', linewidth=1,
            ticks='outside', tickcolor='#999999', zeroline=False,
            title_font=dict(size=21, family=BOLD_FONT, color='#000000'),
            tickfont=dict(size=18, family=BOLD_FONT, color='#000000'),
        ),
        legend=dict(
            font=dict(size=18, family=BOLD_FONT, color='#000000'),
            bgcolor='rgba(255,255,255,0.9)',
            bordercolor='#cccccc', borderwidth=1,
        ),
        coloraxis_colorbar=dict(
            title_font=dict(size=18, family=BOLD_FONT, color='#000000'),
            tickfont=dict(size=16, family=BOLD_FONT, color='#000000'),
            outlinecolor='#cccccc', outlinewidth=1,
        ),
        hoverlabel=dict(
            bgcolor='white', bordercolor='#cccccc',
            font=dict(family=BOLD_FONT, size=17, color='#000000'),
        ),
    )
    return fig


# ==================== 数据获取函数 ====================

@st.cache_resource
def authorize_credentials():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    return creds


def fetch_google_sheet_data(range_name):
    try:
        creds = authorize_credentials()
        service = build('sheets', 'v4', credentials=creds)
        sheet = service.spreadsheets()
        result = sheet.values().get(spreadsheetId=SPREADSHEET_ID, range=range_name).execute()
        values = result.get('values', [])
        if not values:
            return pd.DataFrame()
        headers = values[0]
        data = values[1:]
        adjusted_data = []
        for row in data:
            adjusted_row = row + [None] * (len(headers) - len(row))
            adjusted_data.append(adjusted_row)
        return pd.DataFrame(adjusted_data, columns=headers)
    except Exception as e:
        st.error(f"读取 Google Sheet 出错: {str(e)}")
        return pd.DataFrame()


@st.cache_resource
def connect_to_database():
    try:
        config = configparser.ConfigParser()
        config.read('sql_credentials.txt')
        mysql_config = {
            'host': config['MySQL']['host'],
            'port': config['MySQL'].getint('port', 3306),
            'user': config['MySQL']['user'],
            'password': config['MySQL']['password'],
            'database': config['MySQL']['database']
        }
        conn = mysql.connector.connect(**mysql_config)
        return conn
    except Exception as e:
        st.error(f"数据库连接失败: {str(e)}")
        return None


def fetch_mysql_data():
    try:
        conn = connect_to_database()
        if not conn:
            return pd.DataFrame()
        if not conn.is_connected():
            conn.reconnect(attempts=3, delay=1)
        query = """
        SELECT
            Event_ID, University_CN, University_EN,
            Country_CN, Country_EN, Job_CN, Job_EN,
            Description, Title_CN, Title_EN,
            Date, IS_Public, IS_Deleted
        FROM GISource
        WHERE IS_Deleted = 0
        ORDER BY Date DESC
        """
        df = pd.read_sql(query, conn)
        return df
    except Exception as e:
        st.cache_resource.clear()
        st.error(f"读取数据库出错: {str(e)}")
        return pd.DataFrame()


# ==================== 数据处理函数 ====================

def parse_db_description(df):
    if df.empty:
        return df
    url_pattern = r"URL:\s*(https?://[^\s<]+)"
    df['Extracted_Source'] = df['Description'].str.extract(url_pattern, flags=re.IGNORECASE)
    date_pattern = r"Deadline:\s*(\d{4}-\d{2}-\d{2}|Soon)"
    df['Extracted_Deadline'] = df['Description'].str.extract(date_pattern, flags=re.IGNORECASE)
    df['Composite_Key'] = (
        df['Extracted_Source'].fillna('').str.strip() + "_" +
        df['Extracted_Deadline'].fillna('').str.strip()
    )
    return df


def prepare_sheet_data(df):
    if df.empty:
        return df

    def format_deadline(val):
        if pd.isna(val) or val == '':
            return ''
        if str(val).strip().lower() == 'soon':
            return 'Soon'
        try:
            num_val = float(str(val).strip())
            if 1 <= num_val <= 100000:
                excel_date = pd.Timestamp('1899-12-30') + pd.Timedelta(days=num_val)
                return excel_date.strftime('%Y-%m-%d')
        except (ValueError, TypeError):
            pass
        try:
            return pd.to_datetime(val).strftime('%Y-%m-%d')
        except Exception:
            return ''

    df['Deadline_Str'] = df['Deadline'].apply(format_deadline)
    df['Composite_Key'] = (
        df['Source'].fillna('').str.strip() + "_" +
        df['Deadline_Str'].str.strip()
    )
    return df


def merge_data():
    with st.spinner('正在从 Google Sheet 读取数据...'):
        filled_data = fetch_google_sheet_data('Filled')
    with st.spinner('正在从数据库读取数据...'):
        db_data = fetch_mysql_data()

    if filled_data.empty or db_data.empty:
        st.warning("数据为空，无法生成报表")
        return pd.DataFrame()

    db_data = parse_db_description(db_data)
    filled_data = prepare_sheet_data(filled_data)

    merge_cols = ['Composite_Key', 'Direction', 'University_CN']
    label_cols = [c for c in ['WX_Label1', 'WX_Label2', 'WX_Label3', 'WX_Label4', 'WX_Label5']
                  if c in filled_data.columns]
    merge_cols.extend(label_cols)
    geo_cols = [c for c in ['Physical_Geo', 'Human_Geo', 'Urban', 'GIS', 'RS', 'GNSS']
                if c in filled_data.columns]
    merge_cols.extend(geo_cols)

    merged_df = pd.merge(
        db_data,
        filled_data[merge_cols],
        on='Composite_Key',
        how='inner',
        suffixes=('_DB', '_Sheet')
    )

    if not merged_df.empty:
        def normalize_text(s):
            s = s.str.strip()
            s = s.str.replace(r'\s+', ' ', regex=True)
            s = s.str.replace('\u3000', ' ')  # 全角空格
            s = s.str.replace(r'[\ufeff\u200b\u00a0]', '', regex=True)  # BOM / 零宽空格 / 不间断空格
            return s

        text_cols = ['University_CN', 'University_EN', 'Country_CN', 'Country_EN',
                     'Job_CN', 'Job_EN', 'Direction', 'University_CN_DB']
        for col in text_cols:
            if col in merged_df.columns:
                merged_df[col] = normalize_text(merged_df[col].astype(str))

        merged_df['Date'] = pd.to_datetime(merged_df['Date'])

        def parse_deadline(val, entry_date):
            if pd.isna(val) or val == '':
                return pd.NaT
            if str(val).strip().lower() == 'soon':
                return entry_date + timedelta(days=30)
            try:
                num_val = float(str(val).strip())
                if 1 <= num_val <= 100000:
                    return pd.Timestamp('1899-12-30') + pd.Timedelta(days=num_val)
            except (ValueError, TypeError):
                pass
            try:
                return pd.to_datetime(val)
            except Exception:
                return pd.NaT

        merged_df['Extracted_Deadline_Date'] = merged_df.apply(
            lambda row: parse_deadline(row['Extracted_Deadline'], row['Date']),
            axis=1
        )

    return merged_df


def compute_lead_time(df):
    if df.empty or 'Extracted_Deadline_Date' not in df.columns:
        return df
    out = df.copy()
    out['Lead_Time'] = (out['Extracted_Deadline_Date'] - out['Date']).dt.days
    return out


# ==================== 可视化组件 ====================

def display_kpi_metrics(filtered_data):
    col1, col2, col3, col4 = st.columns(4)
    total = len(filtered_data)
    uni_col = 'University_CN_DB' if 'University_CN_DB' in filtered_data.columns else 'University_CN'
    countries = filtered_data['Country_CN'].nunique() if not filtered_data.empty else 0
    universities = filtered_data[uni_col].nunique() if not filtered_data.empty else 0

    avg_lead = 0
    if not filtered_data.empty and 'Extracted_Deadline_Date' in filtered_data.columns:
        tmp = compute_lead_time(filtered_data)
        valid = tmp[(tmp['Lead_Time'].notna()) & (tmp['Lead_Time'] >= 0)]
        avg_lead = valid['Lead_Time'].mean() if not valid.empty else 0

    col1.metric("📊 收录岗位总数", f"{total:,}")
    col2.metric("🌍 覆盖国家/地区", countries)
    col3.metric("🎓 覆盖高校", universities)
    col4.metric("⏱️ 平均提前天数", f"{avg_lead:.0f} 天")


def display_time_series(filtered_data):
    st.subheader("📈 岗位类型趋势（按截止日期）")
    if filtered_data.empty:
        st.info("暂无数据")
        return

    df = filtered_data.copy()
    if 'Extracted_Deadline_Date' not in df.columns:
        st.info("暂无截止日期数据")
        return

    df = df[df['Extracted_Deadline_Date'].notna()].copy()
    if df.empty:
        st.info("暂无有效截止日期数据")
        return

    df['Month'] = df['Extracted_Deadline_Date'].dt.to_period('M').apply(lambda p: p.start_time)
    monthly_job = df.groupby(['Month', 'Job_CN']).size().reset_index(name='Count')

    top_jobs = df['Job_CN'].value_counts().head(6).index.tolist()
    monthly_job['Job_CN'] = monthly_job['Job_CN'].where(monthly_job['Job_CN'].isin(top_jobs), '其他')
    monthly_job = monthly_job.groupby(['Month', 'Job_CN'])['Count'].sum().reset_index()

    # 优化后的学术配色：饱和度适中、色相差异明显、整体和谐统一
    TREND_COLORS = [
        '#3a7fc1',  # 深蓝
        '#e8834e',  # 暖橙
        '#58a667',  # 草绿
        '#9b6dbf',  # 紫色
        '#d4556a',  # 玫红
        '#4fb8c0',  # 青蓝
        '#b5a642',  # 橄榄金
    ]
    fig = go.Figure()
    for i, job in enumerate(top_jobs + ['其他']):
        subset = monthly_job[monthly_job['Job_CN'] == job].sort_values('Month')
        if subset.empty:
            continue
        color = TREND_COLORS[i % len(TREND_COLORS)]
        fig.add_trace(go.Scatter(
            x=subset['Month'], y=subset['Count'],
            name=job, stackgroup='one',
            mode='lines',
            line=dict(width=1.5, color=color),
            fillcolor=color,
            opacity=0.82,
        ))

    apply_academic_style(fig, height=490)
    fig.update_layout(
        xaxis_title='截止日期（月）', yaxis_title='岗位数',
        hovermode='x unified',
        legend=dict(
            orientation='h',          # 水平排列
            yanchor='top',
            y=-0.18,                  # 图表下方
            xanchor='center',
            x=0.5,
            title_text='',            # 不显示"岗位类型"标题，节省空间
            font=dict(size=15, family=BOLD_FONT, color='#000000'),
            bgcolor='rgba(255,255,255,0.85)',
            bordercolor='#cccccc',
            borderwidth=1,
        ),
        margin=dict(l=85, r=30, t=30, b=100),  # 底部留足图例空间
    )
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def display_world_map(filtered_data):
    st.subheader("🗺️ 全球地理分布")
    if filtered_data.empty or 'Country_EN' not in filtered_data.columns:
        st.info("暂无数据")
        return

    df = compute_lead_time(filtered_data)
    uni_col = 'University_CN_DB' if 'University_CN_DB' in df.columns else 'University_CN'

    stats = df.groupby(['Country_EN', 'Country_CN']).agg(
        岗位数=('Event_ID', 'count'),
        高校数=(uni_col, 'nunique'),
        平均提前天数=('Lead_Time', lambda x: x[x >= 0].mean() if (x >= 0).any() else np.nan),
    ).reset_index()
    stats['平均提前天数'] = stats['平均提前天数'].round(1)
    stats['hover_text'] = (
        '<b>' + stats['Country_CN'] + ' (' + stats['Country_EN'] + ')</b><br>'
        + '岗位数：' + stats['岗位数'].astype(str)
        + '<br>高校数：' + stats['高校数'].astype(str)
        + '<br>平均提前天数：' + stats['平均提前天数'].fillna(0).astype(str)
    )

    fig = go.Figure(go.Choropleth(
        locations=stats['Country_EN'],
        locationmode='country names',
        z=stats['岗位数'],
        text=stats['hover_text'],
        hoverinfo='text',
        colorscale=[
            [0, '#f7fcf5'], [0.125, '#e5f5e0'], [0.25, '#c7e9c0'],
            [0.375, '#a1d99b'], [0.5, '#74c476'], [0.625, '#41ab5d'],
            [0.75, '#238b45'], [0.875, '#006d2c'], [1, '#00441b'],
        ],
        marker_line_color='#cccccc',
        marker_line_width=0.5,
        colorbar=dict(
            title=dict(text='岗位数', font=dict(family=BOLD_FONT, size=18, color='#000000')),
            tickfont=dict(family=BOLD_FONT, size=16, color='#000000'),
            outlinecolor='#cccccc', outlinewidth=1,
            len=0.6, y=0.5,
        ),
    ))
    fig.update_layout(
        title_text='',
        font=dict(family=BOLD_FONT, size=19, color='#000000'),
        paper_bgcolor='rgba(0,0,0,0)',
        height=560,
        margin=dict(l=10, r=10, t=20, b=10),
        geo=dict(
            showframe=False, showcoastlines=True, coastlinecolor='#b0b0b0',
            showland=True, landcolor='#f5f5f5',
            showocean=True, oceancolor='#f0f4f8',
            showcountries=True, countrycolor='#d0d0d0', countrywidth=0.4,
            projection_type='natural earth',
        ),
        hoverlabel=dict(
            bgcolor='white', bordercolor='#cccccc',
            font=dict(family=BOLD_FONT, size=17, color='#000000'),
        ),
    )
    static_config = {
        **PLOTLY_CONFIG,
        'scrollZoom': False,
        'doubleClick': False,
        'dragmode': False,
    }
    st.plotly_chart(fig, use_container_width=True, config=static_config)


def display_sankey(filtered_data):
    st.subheader("🔀 维度关联分析")
    if filtered_data.empty:
        st.info("暂无数据")
        return

    geo_map = {
        'Physical_Geo': '自然地理',
        'Human_Geo': '人文地理',
        'Urban': '城市研究',
        'GIS': '地理信息科学',
        'RS': '遥感',
        'GNSS': '卫星导航',
    }
    available_geo = {k: v for k, v in geo_map.items() if k in filtered_data.columns}
    if not available_geo or 'Job_CN' not in filtered_data.columns:
        st.info("缺少所需数据列")
        return

    job_counts = filtered_data['Job_CN'].value_counts().head(6)
    left_labels = job_counts.index.tolist()
    right_labels = list(available_geo.values())
    all_labels = left_labels + right_labels

    left_idx = {lab: i for i, lab in enumerate(left_labels)}
    right_idx = {lab: i + len(left_labels) for i, lab in enumerate(right_labels)}

    sources, targets, values = [], [], []
    for col_en, col_cn in available_geo.items():
        col_data = pd.to_numeric(filtered_data[col_en], errors='coerce').fillna(0)
        mask = col_data == 1
        if not mask.any():
            continue
        subset = filtered_data.loc[mask, 'Job_CN'].value_counts()
        for job, cnt in subset.items():
            if job in left_idx:
                sources.append(left_idx[job])
                targets.append(right_idx[col_cn])
                values.append(cnt)

    if not values:
        st.info("暂无有效关联数据")
        return

    node_colors = (
        [ACADEMIC_COLORS[i % len(ACADEMIC_COLORS)] for i in range(len(left_labels))] +
        ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2', '#59a14f', '#edc948'][:len(right_labels)]
    )

    n_left = len(left_labels)
    n_right = len(right_labels)
    margin_y = 0.03
    node_x = [0.25] * n_left + [0.75] * n_right
    node_y = []
    for i in range(n_left):
        node_y.append(margin_y + i * (1.0 - 2 * margin_y) / max(n_left - 1, 1))
    for i in range(n_right):
        node_y.append(margin_y + i * (1.0 - 2 * margin_y) / max(n_right - 1, 1))

    empty_labels = [''] * len(all_labels)

    fig = go.Figure(go.Sankey(
        arrangement='fixed',
        textfont=dict(family=BOLD_FONT, size=18, color='#000000'),
        node=dict(
            pad=25, thickness=14,
            label=empty_labels,
            color=node_colors,
            line=dict(color='#cccccc', width=0.5),
            x=node_x,
            y=node_y,
        ),
        link=dict(
            source=sources,
            target=targets,
            value=values,
            color=[
                f'rgba({int(node_colors[s][1:3],16)},{int(node_colors[s][3:5],16)},{int(node_colors[s][5:7],16)},0.4)'
                for s in sources
            ],
        ),
    ))

    annotations = []
    for i, lab in enumerate(left_labels):
        annotations.append(dict(
            x=0.18, y=node_y[i],
            xref='paper', yref='paper',
            text=f'<b>{lab}</b>',
            showarrow=False,
            xanchor='right',
            font=dict(family=BOLD_FONT, size=17, color='#000000'),
        ))
    for i, lab in enumerate(right_labels):
        annotations.append(dict(
            x=0.82, y=node_y[n_left + i],
            xref='paper', yref='paper',
            text=f'<b>{lab}</b>',
            showarrow=False,
            xanchor='left',
            font=dict(family=BOLD_FONT, size=17, color='#000000'),
        ))

    apply_academic_style(fig, height=560)
    fig.update_layout(
        margin=dict(l=160, r=160, t=30, b=30),
        annotations=annotations,
    )
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    # 提供白色背景的下载按钮，避免透明背景在导出时渲染为黑色
    try:
        import kaleido  # noqa: F401
        fig_export = go.Figure(fig)
        fig_export.update_layout(
            paper_bgcolor='white',
            plot_bgcolor='white',
            width=2400,
            height=1400,
        )
        img_bytes = fig_export.to_image(format='png', scale=3)
        st.download_button(
            label="📥 下载维度关联分析图",
            data=img_bytes,
            file_name="维度关联分析.png",
            mime="image/png",
            key="download_sankey",
        )
    except Exception:
        pass


def display_sunburst(filtered_data):
    st.subheader("🌐 层级结构分析")
    if filtered_data.empty:
        st.info("暂无数据")
        return

    uni_col = 'University_CN_DB' if 'University_CN_DB' in filtered_data.columns else 'University_CN'
    df = filtered_data[['Country_CN', uni_col, 'Job_CN']].dropna()
    if df.empty:
        st.info("暂无数据")
        return

    df = df.rename(columns={uni_col: 'University'})

    top_countries = df['Country_CN'].value_counts().head(10).index
    df = df[df['Country_CN'].isin(top_countries)]

    df['count'] = 1
    SUNBURST_COLORS = [
        '#8da0cb', '#a6d854', '#ffd92f', '#e78ac3', '#66c2a5',
        '#fc8d62', '#b3b3b3', '#e5c494', '#78c679', '#beaed4',
    ]
    fig = px.sunburst(
        df,
        path=['Country_CN', 'University', 'Job_CN'],
        values='count',
        color_discrete_sequence=SUNBURST_COLORS,
    )
    apply_academic_style(fig, height=800)
    fig.update_layout(margin=dict(l=10, r=10, t=70, b=10))
    fig.update_traces(
        textfont=dict(family=BOLD_FONT, size=17),
        insidetextorientation='radial',
        marker=dict(line=dict(color='#ffffff', width=1.5)),
    )
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def display_radar(filtered_data):
    st.subheader("🎯 国家画像对比")
    if filtered_data.empty:
        st.info("暂无数据")
        return

    uni_col = 'University_CN_DB' if 'University_CN_DB' in filtered_data.columns else 'University_CN'
    df = compute_lead_time(filtered_data)

    top_countries = df['Country_CN'].value_counts().head(5).index.tolist()
    metrics_data = []
    for country in top_countries:
        subset = df[df['Country_CN'] == country]
        valid_lt = subset[subset['Lead_Time'] >= 0]['Lead_Time']
        metrics_data.append({
            '国家': country,
            '岗位数量': len(subset),
            '高校覆盖': subset[uni_col].nunique(),
            '方向多样性': subset['Direction'].nunique() if 'Direction' in subset.columns else 0,
            '平均提前天数': valid_lt.mean() if not valid_lt.empty else 0,
            '岗位类型多样性': subset['Job_CN'].nunique(),
        })

    metrics_df = pd.DataFrame(metrics_data)
    dimensions = ['岗位数量', '高校覆盖', '方向多样性', '平均提前天数', '岗位类型多样性']

    for dim in dimensions:
        max_val = metrics_df[dim].max()
        metrics_df[f'{dim}_norm'] = metrics_df[dim] / max_val if max_val > 0 else 0

    fig = go.Figure()
    for i, row in metrics_df.iterrows():
        values = [row[f'{d}_norm'] for d in dimensions]
        values.append(values[0])
        hover_raw = [row[d] for d in dimensions]
        hover_text = [f'{d}: {v:.1f}' if isinstance(v, float) else f'{d}: {v}'
                      for d, v in zip(dimensions, hover_raw)]

        fig.add_trace(go.Scatterpolar(
            r=values,
            theta=dimensions + [dimensions[0]],
            name=row['国家'],
            line=dict(color=ACADEMIC_COLORS[i], width=2),
            fill='toself',
            fillcolor=ACADEMIC_COLORS[i].replace(')', ',0.08)').replace('rgb', 'rgba')
                      if 'rgb' in ACADEMIC_COLORS[i] else None,
            opacity=0.85,
            text=hover_text + [hover_text[0]],
            hoverinfo='text+name',
        ))

    apply_academic_style(fig, height=480)
    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True, range=[0, 1.05],
                gridcolor='#e0e0e0', linecolor='#cccccc',
                tickfont=dict(size=16, family=BOLD_FONT, color='#000000'),
            ),
            angularaxis=dict(
                linecolor='#cccccc',
                tickfont=dict(family=BOLD_FONT, size=18, color='#000000'),
            ),
            bgcolor='rgba(0,0,0,0)',
        ),
        legend=dict(x=1.05, y=1, font=dict(size=18, family=BOLD_FONT, color='#000000')),
    )
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def display_lead_time_box(filtered_data):
    st.subheader("📦 提前天数分布")
    if filtered_data.empty:
        st.info("暂无数据")
        return

    df = compute_lead_time(filtered_data)
    valid = df[(df['Lead_Time'].notna()) & (df['Lead_Time'] >= 0) & (df['Lead_Time'] <= 365)]
    if valid.empty:
        st.info("暂无有效时效性数据")
        return

    group_opts = {'国家': 'Country_CN', '岗位类型': 'Job_CN'}
    group_name = st.selectbox("分组维度", list(group_opts.keys()), index=1, key='box_group')
    group_col = group_opts[group_name]

    top_groups = valid[group_col].value_counts().head(8).index.tolist()
    plot_data = valid[valid[group_col].isin(top_groups)]

    BOX_COLORS = [
        '#e41a1c', '#377eb8', '#4daf4a', '#ff7f00', '#984ea3',
        '#a65628', '#f781bf', '#1b9e77',
    ]
    fig = go.Figure()
    for i, grp in enumerate(top_groups):
        subset = plot_data[plot_data[group_col] == grp]
        fig.add_trace(go.Box(
            y=subset['Lead_Time'],
            name=grp,
            marker_color=BOX_COLORS[i % len(BOX_COLORS)],
            line_color=BOX_COLORS[i % len(BOX_COLORS)],
            boxmean='sd',
            opacity=0.85,
        ))

    apply_academic_style(fig, height=480)
    fig.update_layout(
        yaxis_title='提前天数',
        yaxis_rangemode='tozero',
        showlegend=False,
        xaxis_tickangle=-25,
    )
    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


def display_calendar_heatmap(all_data, start_date, end_date):
    st.subheader("📅 数据采集日历")
    if all_data.empty:
        st.info("暂无数据")
        return

    df = all_data.copy()
    df['date'] = df['Date'].dt.date
    df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
    if df.empty:
        st.info("该时间范围内无入库数据")
        return

    daily = df.groupby('date').size().reset_index(name='count')
    daily['date'] = pd.to_datetime(daily['date'])

    date_min, date_max = daily['date'].min(), daily['date'].max()
    all_dates = pd.date_range(date_min, date_max, freq='D')
    full = pd.DataFrame({'date': all_dates})
    full = full.merge(daily, on='date', how='left').fillna(0)
    full['count'] = full['count'].astype(int)

    full['weekday'] = full['date'].dt.weekday  # 0=Mon … 6=Sun
    full['week_start'] = full['date'] - pd.to_timedelta(full['weekday'], unit='D')
    full['month_label'] = full['date'].dt.strftime('%Y-%m')

    weeks = sorted(full['week_start'].unique())
    week_idx = {w: i for i, w in enumerate(weeks)}
    full['week_idx'] = full['week_start'].map(week_idx)

    weekday_labels = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

    hover_text = full.apply(
        lambda r: f"{r['date'].strftime('%Y-%m-%d')} ({weekday_labels[r['weekday']]})<br>收录：{r['count']} 条",
        axis=1,
    )

    fig = go.Figure(go.Heatmap(
        x=full['week_idx'],
        y=full['weekday'],
        z=full['count'],
        text=hover_text,
        hoverinfo='text',
        colorscale=[
            [0, '#ebedf0'],
            [0.25, '#9ecae1'],
            [0.5, '#4292c6'],
            [0.75, '#2171b5'],
            [1, '#08306b'],
        ],
        showscale=True,
        colorbar=dict(
            title=dict(text='收录数', font=dict(family=BOLD_FONT, size=18, color='#000000')),
            tickfont=dict(family=BOLD_FONT, size=16, color='#000000'),
            outlinecolor='#cccccc', outlinewidth=1,
            len=0.6,
        ),
        xgap=3,
        ygap=3,
    ))

    month_ticks = []
    month_labels_list = []
    seen = set()
    for _, row in full.iterrows():
        ml = row['month_label']
        if ml not in seen:
            seen.add(ml)
            month_ticks.append(row['week_idx'])
            month_labels_list.append(row['date'].strftime('%Y-%m'))

    fig.update_layout(
        title_text='',
        font=dict(family=BOLD_FONT, size=19, color='#000000'),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        height=180,
        margin=dict(l=85, r=30, t=25, b=10),
        xaxis=dict(
            tickvals=month_ticks,
            ticktext=month_labels_list,
            showgrid=False,
            side='top',
            tickfont=dict(family=BOLD_FONT, size=16, color='#000000'),
        ),
        yaxis=dict(
            tickvals=list(range(7)),
            ticktext=weekday_labels,
            autorange='reversed',
            showgrid=False,
            tickfont=dict(family=BOLD_FONT, size=17, color='#000000'),
        ),
        hoverlabel=dict(
            bgcolor='white', bordercolor='#cccccc',
            font=dict(family=BOLD_FONT, size=17, color='#000000'),
        ),
    )
    calendar_config = {
        'toImageButtonOptions': {
            'format': 'png',
            'width': 2400,
            'height': 500,
            'scale': 3,
        },
    }
    st.plotly_chart(fig, use_container_width=True, config=calendar_config)


def display_direction_wordcloud(filtered_data):
    st.subheader("☁️ 研究方向词云")
    if filtered_data.empty or 'Direction' not in filtered_data.columns:
        st.info("暂无数据")
        return

    directions = filtered_data['Direction'].dropna()
    directions = directions[directions.str.strip() != '']
    if directions.empty:
        st.info("暂无研究方向数据")
        return

    STOPWORDS = {
        'the', 'of', 'and', 'in', 'for', 'to', 'a', 'an', 'is', 'are',
        'with', 'on', 'at', 'by', 'from', 'or', 'as', 'be', 'was', 'were',
        'it', 'its', 'this', 'that', 'not', 'but', 'has', 'have', 'had',
        'do', 'does', 'did', 'will', 'would', 'can', 'could', 'should',
        'may', 'might', 'shall', 'must', 'need', 'about', 'into', 'over',
        'such', 'no', 'than', 'too', 'very', 'just', 'also', 'more',
        'other', 'some', 'any', 'each', 'every', 'all', 'both', 'few',
        'between', 'through', 'during', 'before', 'after', 'above', 'below',
        'up', 'down', 'out', 'off', 'under', 'again', 'further', 'then',
        'once', 'here', 'there', 'when', 'where', 'why', 'how', 'what',
        'which', 'who', 'whom', 'their', 'them', 'these', 'those', 'being',
        'been', 'having', 'doing', 'etc', 'e', 'g',
    }

    all_text = ' '.join(directions.astype(str))
    words = all_text.lower().split()
    words = [w.strip('.,;:!?()[]{}"\'/\\-') for w in words]
    words = [w for w in words if len(w) > 1 and w not in STOPWORDS]
    if not words:
        st.info("分词后无有效词汇")
        return

    freq = pd.Series(words).value_counts().to_dict()
    cmap_blue = LinearSegmentedColormap.from_list(
        'acad_blue', ['#6baed6', '#2171b5', '#08519c', '#2c5f8a', '#08306b']
    )

    wc = WordCloud(
        width=1200, height=550, background_color='white',
        max_words=120, colormap=cmap_blue,
        prefer_horizontal=0.75, min_font_size=11, max_font_size=110,
        font_step=2, relative_scaling=0.5, margin=12,
    ).generate_from_frequencies(freq)

    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=150)
    ax.imshow(wc, interpolation='bilinear')
    ax.axis('off')
    fig.patch.set_alpha(0)
    ax.set_facecolor('none')
    plt.tight_layout(pad=0.3)
    st.pyplot(fig, transparent=True)

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=300, bbox_inches='tight', transparent=True)
    buf.seek(0)
    st.download_button(
        label="📥 下载研究方向词云",
        data=buf,
        file_name="研究方向词云.png",
        mime="image/png",
        key="download_direction_wc",
    )
    plt.close(fig)


def display_label_wordcloud(filtered_data):
    st.subheader("🏷️ 学科标签词云")
    label_cols = [c for c in ['WX_Label1', 'WX_Label2', 'WX_Label3', 'WX_Label4', 'WX_Label5']
                  if c in filtered_data.columns]
    if filtered_data.empty or not label_cols:
        st.info("暂无学科标签数据")
        return

    all_labels = []
    for col in label_cols:
        vals = filtered_data[col].dropna()
        vals = vals[vals.str.strip() != '']
        all_labels.extend(vals.tolist())

    if not all_labels:
        st.info("暂无学科标签数据")
        return

    freq = pd.Series(all_labels).value_counts().to_dict()
    cmap_warm = LinearSegmentedColormap.from_list(
        'acad_warm', ['#fdae6b', '#f16913', '#d94801', '#a63603', '#7f2704']
    )

    font_path = None
    for fp in [
        'C:/Windows/Fonts/msyh.ttc',
        'C:/Windows/Fonts/simhei.ttf',
        'C:/Windows/Fonts/simsun.ttc',
    ]:
        if os.path.exists(fp):
            font_path = fp
            break

    wc_kwargs = dict(
        width=1200, height=550, background_color='white',
        max_words=100, colormap=cmap_warm,
        prefer_horizontal=0.75, min_font_size=14, max_font_size=100,
        font_step=2, relative_scaling=0.5, margin=12,
    )
    if font_path:
        wc_kwargs['font_path'] = font_path

    wc = WordCloud(**wc_kwargs).generate_from_frequencies(freq)

    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=150)
    ax.imshow(wc, interpolation='bilinear')
    ax.axis('off')
    fig.patch.set_alpha(0)
    ax.set_facecolor('none')
    plt.tight_layout(pad=0.3)
    st.pyplot(fig, transparent=True)

    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=300, bbox_inches='tight', transparent=True)
    buf.seek(0)
    st.download_button(
        label="📥 下载学科标签词云",
        data=buf,
        file_name="学科标签词云.png",
        mime="image/png",
        key="download_label_wc",
    )
    plt.close(fig)


# ==================== 主程序 ====================

def main():
    st.set_page_config(
        page_title="全球 GIS 学术岗位市场分析",
        page_icon="🌍",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    st.markdown(
        "<h1 style='text-align:center; font-family:Georgia,serif; color:#1a1a1a;'>"
        "全球 GIS 学术岗位市场分析</h1>"
        "<p style='text-align:center; font-family:Georgia,serif; color:#666; margin-top:-10px;'>"
        "Global GIS Academic Position Market Analysis &nbsp;|&nbsp; Powered by GISource</p>",
        unsafe_allow_html=True,
    )
    st.markdown("---")

    with st.sidebar:
        st.header("⚙️ 筛选条件")

        current_year = datetime.now(china_tz).year
        last_year = current_year - 1

        range_options = [
            "最近 30 天",
            "最近 90 天",
            "最近 180 天",
            "最近 365 天",
            f"今年（{current_year}）",
            f"去年（{last_year}）",
            "全部数据",
        ]
        selected_range = st.selectbox("时间范围", range_options, index=1)

        st.markdown("---")
        st.caption("数据来源：Google Sheets & MySQL 数据库，切换时间范围自动刷新。")

    with st.spinner('正在加载数据...'):
        data = merge_data()

    if data.empty:
        st.error("❌ 无法加载数据，请检查数据源连接。")
        return

    today = datetime.now(china_tz).date()

    use_deadline = False
    if selected_range.startswith("今年"):
        start_date = date(current_year, 1, 1)
        end_date = today
        deadline_col = 'Extracted_Deadline_Date'
        if deadline_col in data.columns:
            use_deadline = True
            filtered_data = data[
                (data[deadline_col].notna())
                & (data[deadline_col].dt.date >= start_date)
                & (data[deadline_col].dt.date <= end_date)
            ]
        else:
            filtered_data = data[(data['Date'].dt.date >= start_date) & (data['Date'].dt.date <= end_date)]
    elif selected_range.startswith("去年"):
        start_date = date(last_year, 1, 1)
        end_date = date(last_year, 12, 31)
        deadline_col = 'Extracted_Deadline_Date'
        if deadline_col in data.columns:
            use_deadline = True
            filtered_data = data[
                (data[deadline_col].notna())
                & (data[deadline_col].dt.date >= start_date)
                & (data[deadline_col].dt.date <= end_date)
            ]
        else:
            filtered_data = data[(data['Date'].dt.date >= start_date) & (data['Date'].dt.date <= end_date)]
    elif selected_range == "全部数据":
        start_date = date(2000, 1, 1)
        end_date = today
        filtered_data = data[(data['Date'].dt.date >= start_date) & (data['Date'].dt.date <= end_date)]
    else:
        days = int(''.join(filter(str.isdigit, selected_range)))
        start_date = today - timedelta(days=days)
        end_date = today
        filtered_data = data[(data['Date'].dt.date >= start_date) & (data['Date'].dt.date <= end_date)]

    date_col = 'Extracted_Deadline_Date' if use_deadline else 'Date'

    st.caption(
        f"当前显示 **{len(filtered_data):,}** 条岗位数据"
        f"（共 {len(data):,} 条），时间范围：{start_date} 至 {end_date}"
    )

    display_kpi_metrics(filtered_data)
    st.markdown("---")

    display_time_series(filtered_data)
    st.markdown("---")

    display_calendar_heatmap(data, start_date, end_date)
    st.markdown("---")

    display_world_map(filtered_data)
    st.markdown("---")

    display_sankey(filtered_data)
    st.markdown("---")

    display_sunburst(filtered_data)
    st.markdown("---")

    col_left, col_right = st.columns(2)
    with col_left:
        display_radar(filtered_data)
    with col_right:
        display_lead_time_box(filtered_data)

    st.markdown("---")

    wc_left, wc_right = st.columns(2)
    with wc_left:
        display_direction_wordcloud(filtered_data)
    with wc_right:
        display_label_wordcloud(filtered_data)

    st.markdown("---")
    st.markdown(
        "<div style='text-align:center; color:#999; font-family:Georgia,serif; font-size:13px;'>"
        "GISource · 全球 GIS 学术岗位市场分析 &nbsp;|&nbsp; "
        f"更新时间：{datetime.now(china_tz).strftime('%Y-%m-%d %H:%M:%S')} CST"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
