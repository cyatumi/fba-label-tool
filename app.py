import streamlit as st
from pypdf import PdfReader, PdfWriter, PageObject, Transformation
import io

# ==========================================
# 定数・設定
# ==========================================
MM_TO_PT = 2.83465
PAGE_WIDTH_PT = 210 * MM_TO_PT  # A4 幅
PAGE_HEIGHT_PT = 297 * MM_TO_PT # A4 高さ

# ラベル設定データ
LAYOUTS = {
    "商品ラベル (24面 / 3列x8段)": {
        "description": "FBA商品用 (EDT-FBA24100等)",
        "cols": 3,
        "rows": 8,
        "margin_top_mm": 21.2,
        "margin_left_mm": 6.0,
        "label_w_mm": 66.0,
        "label_h_mm": 33.9,
        "user_flow": "vertical",
        "src_flow": "vertical",
        "default_cut": 1.5,    # 商品ラベル：ゴミ取りON
        "default_adj_y": -1.5  # 商品ラベル：位置微調整
    },
    "配送ラベル (ヤマト 2面 / 1列x2段)": {
        "description": "ヤマト パートナーキャリア (IJ-A4等)",
        "cols": 1,
        "rows": 2,
        "margin_top_mm": 0.0,
        "margin_left_mm": 0.0,
        "label_w_mm": 210.0,
        "label_h_mm": 148.5,
        "user_flow": "vertical",
        "src_flow": "vertical",
        "default_cut": 0.0,    # ヤマト：カットしない
        "default_adj_y": -8.0  # ★修正：初期値を -8.0mm に設定！
    },
    "商品ラベル (40面 / 4列x10段)": {
        "description": "FBA商品用 (コクヨ・エーワン等)",
        "cols": 4,
        "rows": 10,
        "margin_top_mm": 12.0,
        "margin_left_mm": 6.0,
        "label_w_mm": 52.5,
        "label_h_mm": 29.7,
        "user_flow": "horizontal",
        "src_flow": "horizontal",
        "default_cut": 1.0,
        "default_adj_y": 0.0
    }
}

def get_label_coordinates(index, layout, flow_type):
    """ 指定されたインデックスのラベルの左上座標(x, y)を計算 """
    cols = layout["cols"]
    rows = layout["rows"]
    labels_per_page = cols * rows
    
    pos = index % labels_per_page
    
    if flow_type == "vertical":
        col = pos // rows
        row = pos % rows
    else:
        col = pos % cols
        row = pos // cols
    
    m_top = layout["margin_top_mm"] * MM_TO_PT
    m_left = layout["margin_left_mm"] * MM_TO_PT
    l_w = layout["label_w_mm"] * MM_TO_PT
    l_h = layout["label_h_mm"] * MM_TO_PT

    x = m_left + (col * l_w)
    y = PAGE_HEIGHT_PT - m_top - ((row + 1) * l_h)
    
    return x, y, l_w, l_h

def shift_pdf(input_files, start_pos, layout_name, adj_x_mm, adj_y_mm, cut_margin_mm, merge_mode):
    layout = LAYOUTS[layout_name]
    writer = PdfWriter()
    
    skip_count = start_pos - 1
    labels_per_page = layout["cols"] * layout["rows"]
    
    adj_x = adj_x_mm * MM_TO_PT
    adj_y = adj_y_mm * MM_TO_PT
    cut_margin = cut_margin_mm * MM_TO_PT

    source_cells = []
    
    if not isinstance(input_files, list):
        input_files = [input_files]

    for input_file in input_files:
        reader = PdfReader(input_file)
        for page in reader.pages:
            if merge_mode:
                loop_range = 1
            else:
                loop_range = labels_per_page
            
            for i in range(loop_range):
                source_cells.append((page, i))
    
    output_pages = {}

    for i, (src_page, src_index) in enumerate(source_cells):
        
        target_global_index = i + skip_count
        target_page_idx = target_global_index // labels_per_page
        target_pos_in_page = target_global_index % labels_per_page
        
        if target_page_idx > 0:
            continue

        if target_page_idx not in output_pages:
            output_pages[target_page_idx] = PageObject.create_blank_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT)
        
        current_out_page = output_pages[target_page_idx]

        src_x, src_y, l_w, l_h = get_label_coordinates(src_index, layout, layout["src_flow"])
        dst_x, dst_y, _, _     = get_label_coordinates(target_pos_in_page, layout, layout["user_flow"])
        
        # === クッキー型抜き＆移動 ===
        temp_page = PageObject.create_blank_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT)
        temp_page.merge_page(src_page)
        
        tx = dst_x - src_x + adj_x
        ty = dst_y - src_y + adj_y
        op = Transformation().translate(tx=tx, ty=ty)
        temp_page.add_transformation(op)
        
        box_left = dst_x + cut_margin
        box_bottom = dst_y + cut_margin
        box_right = dst_x + l_w - cut_margin
        box_top = dst_y + l_h - cut_margin
        
        temp_page.mediabox.lower_left = (box_left, box_bottom)
        temp_page.mediabox.upper_right = (box_right, box_top)
        temp_page.cropbox.lower_left = (box_left, box_bottom)
        temp_page.cropbox.upper_right = (box_right, box_top)

        current_out_page.merge_page(temp_page)

    if 0 in output_pages:
        writer.add_page(output_pages[0])
    elif len(output_pages) == 0:
        writer.add_page(PageObject.create_blank_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT))
    
    output_stream = io.BytesIO()
    writer.write(output_stream)
    output_stream.seek(0)
    return output_stream

# ==========================================
# Web画面
# ==========================================
st.set_page_config(page_title="FBAラベル調整ツール", layout="centered")

if 'selected_pos' not in st.session_state:
    st.session_state['selected_pos'] = 1

st.title("📦 Amazon FBA ラベル調整ツール")

# サイドバー
st.sidebar.header("設定")
layout_choice = st.sidebar.radio("用紙の種類", list(LAYOUTS.keys()), index=0)
current_layout = LAYOUTS[layout_choice]

# ヤマト結合オプション
merge_mode = False
if "ヤマト" in layout_choice:
    st.sidebar.write("---")
    st.sidebar.caption("ヤマト用オプション")
    merge_mode = st.sidebar.checkbox("複数のPDFを1枚にまとめる", value=True)

st.sidebar.write("---")
st.sidebar.header("微調整・ゴミ取り")

# ラベル切り替え時にスライダーの値を自動リセット
cut_margin = st.sidebar.slider(
    "ゴミ取りカット (mm)", 
    0.0, 5.0, 
    value=current_layout.get("default_cut", 0.0), 
    step=0.1,
    key=f"cut_{layout_choice}" 
)
adj_y = st.sidebar.number_input(
    "上下 (mm)", 
    -20.0, 20.0, 
    value=current_layout.get("default_adj_y", 0.0), 
    step=0.5, 
    key=f"adj_y_{layout_choice}"
)
adj_x = st.sidebar.number_input(
    "左右 (mm)", 
    -20.0, 20.0, 
    value=0.0, 
    step=0.5, 
    key=f"adj_x_{layout_choice}"
)

# メインエリア
uploaded_files = st.file_uploader("PDFをアップロードしてください（複数選択可）", type="pdf", accept_multiple_files=True)

st.write("---")
st.subheader("印刷開始位置を選択")
st.info("👇 **使いかけのシートの「次に印刷したい場所」をクリックしてください**")

# ビジュアル選択
cols_count = current_layout["cols"]
rows_count = current_layout["rows"]
ui_flow = current_layout.get("user_flow", "horizontal")

grid_container = st.container()
with grid_container:
    for r in range(rows_count):
        cols = st.columns(cols_count)
        for c in range(cols_count):
            if ui_flow == "vertical":
                btn_index = (c * rows_count) + r + 1
            else:
                btn_index = (r * cols_count) + c + 1
            
            with cols[c]:
                label_text = f"{btn_index}"
                if st.session_state['selected_pos'] == btn_index:
                    type_setting = "primary"
                    label_text = f"✔ {btn_index}"
                else:
                    type_setting = "secondary"
                
                if st.button(label_text, key=f"btn_{btn_index}", type=type_setting, use_container_width=True):
                    st.session_state['selected_pos'] = btn_index
                    st.rerun()

st.write("")
st.markdown(f"**選択中:** {st.session_state['selected_pos']} 番目の枠から印刷開始")

if uploaded_files:
    st.write("---")
    if st.button(f"変換を実行 ({len(uploaded_files)}ファイル)", type="primary"):
        with st.spinner('作成中...'):
            try:
                result_pdf = shift_pdf(
                    uploaded_files,
                    st.session_state['selected_pos'], 
                    layout_choice, 
                    adj_x, 
                    adj_y, 
                    cut_margin,
                    merge_mode
                )
                st.success("完了しました！")
                st.download_button(
                    label="📄 調整済みPDFをダウンロード",
                    data=result_pdf,
                    file_name="converted_label.pdf",
                    mime="application/pdf"
                )
            except Exception as e:
                st.error(f"エラーが発生しました: {e}")
