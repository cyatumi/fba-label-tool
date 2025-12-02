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
        "user_flow": "vertical",    # 印刷：縦 (上→下)
        "src_flow": "vertical"      # 元データ：縦 (上→下)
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
        "src_flow": "vertical"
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
        "src_flow": "horizontal"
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

def shift_pdf(input_file, start_pos, layout_name, adj_x_mm, adj_y_mm, cut_margin_mm):
    layout = LAYOUTS[layout_name]
    reader = PdfReader(input_file)
    writer = PdfWriter()
    
    skip_count = start_pos - 1
    labels_per_page = layout["cols"] * layout["rows"]
    
    # 単位変換
    adj_x = adj_x_mm * MM_TO_PT
    adj_y = adj_y_mm * MM_TO_PT
    cut_margin = cut_margin_mm * MM_TO_PT

    # 入力PDFの全枠を取得
    source_cells = []
    for page in reader.pages:
        for i in range(labels_per_page):
            source_cells.append((page, i))
    
    # 出力ページ管理用
    output_pages = {}

    for i, (src_page, src_index) in enumerate(source_cells):
        
        target_global_index = i + skip_count
        target_page_idx = target_global_index // labels_per_page
        target_pos_in_page = target_global_index % labels_per_page
        
        # ★重要変更★ 1ページ目(index 0)以外は処理しない（無視する）
        if target_page_idx > 0:
            continue

        # 出力ページオブジェクトの準備
        if target_page_idx not in output_pages:
            output_pages[target_page_idx] = PageObject.create_blank_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT)
        
        current_out_page = output_pages[target_page_idx]

        # 座標取得
        src_x, src_y, l_w, l_h = get_label_coordinates(src_index, layout, layout["src_flow"])
        dst_x, dst_y, _, _     = get_label_coordinates(target_pos_in_page, layout, layout["user_flow"])
        
        # === クッキー型抜き方式 ===
        
        temp_page = PageObject.create_blank_page(width=PAGE_WIDTH_PT, height=PAGE_HEIGHT_PT)
        temp_page.merge_page(src_page)
        
        # 1. 移動
        tx = dst_x - src_x + adj_x
        ty = dst_y - src_y + adj_y
        op = Transformation().translate(tx=tx, ty=ty)
        temp_page.add_transformation(op)
        
        # 2. 型抜き (ゴミ取りカット)
        box_left = dst_x + cut_margin
        box_bottom = dst_y + cut_margin
        box_right = dst_x + l_w - cut_margin
        box_top = dst_y + l_h - cut_margin
        
        temp_page.mediabox.lower_left = (box_left, box_bottom)
        temp_page.mediabox.upper_right = (box_right, box_top)
        temp_page.cropbox.lower_left = (box_left, box_bottom)
        temp_page.cropbox.upper_right = (box_right, box_top)

        # 3. 貼り付け
        current_out_page.merge_page(temp_page)

    # ★1ページ目だけを保存
    if 0 in output_pages:
        writer.add_page(output_pages[0])
    elif len(output_pages) == 0:
        # 万が一何も生成されなかった場合（エラー回避用）に空白ページを入れる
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

# --- サイドバー設定 ---
st.sidebar.header("設定")
layout_choice = st.sidebar.radio("用紙の種類", list(LAYOUTS.keys()), index=0)
current_layout = LAYOUTS[layout_choice]

st.sidebar.write("---")
st.sidebar.header("微調整・ゴミ取り")
cut_margin = st.sidebar.slider("ゴミ取りカット (mm)", min_value=0.0, max_value=5.0, value=1.5, step=0.1)
adj_y = st.sidebar.number_input("上下 (mm)", min_value=-20.0, max_value=20.0, value=-1.5, step=0.5, help="プラスで上へ、マイナスで下へ") # 初期値 -1.5
adj_x = st.sidebar.number_input("左右 (mm)", min_value=-20.0, max_value=20.0, value=0.0, step=0.5, help="プラスで右へ、マイナスで左へ")

# --- メインエリア ---
uploaded_file = st.file_uploader("PDFをアップロードしてください", type="pdf")

st.write("---")
st.subheader("印刷開始位置を選択")
st.info("👇 **使いかけのシートの「次に印刷したい場所」をクリックしてください**")

# ビジュアル選択ボタン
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

# 実行ボタン
if uploaded_file is not None:
    st.write("---")
    if st.button("変換を実行してダウンロード", type="primary"):
        with st.spinner('作成中...'):
            try:
                result_pdf = shift_pdf(
                    uploaded_file, 
                    st.session_state['selected_pos'], 
                    layout_choice, 
                    adj_x, 
                    adj_y, 
                    cut_margin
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