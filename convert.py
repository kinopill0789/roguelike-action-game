import json
import os
import pandas as pd

# 設定項目
TARGET_EXCEL = "game_data.xlsx"
OUTPUT_DIR = "data"
HEADER_ROW = 0  # 1行目が列名なら 0、4行目が列名なら 3 に変更してください

# シート名 -> 出力先JSONファイル名の対応表
SHEET_MAPPING = {
    "武器": "weapons.json",
    "防具": "armors.json",
    "スキル": "skills.json",
    "アイテム": "items.json",
    "モンスター": "enemies.json",
    "部屋": "room_layouts.json",
    # ※ セーブ機能(save_encyclopedia.json)はプレイ記録なのでExcel変換から除外しています
}


def convert_room_sheet(df: pd.DataFrame, output_path: str):
  """部屋シートのフラットな行を id ごとの obstacles リスト形式に変換"""
  rooms_map: dict[str, dict] = {}

  for _, row in df.iterrows():
    rid = str(row["id"]).strip()
    rname = str(row["name"]).strip() if pd.notna(row.get("name")) else rid

    if rid not in rooms_map:
      rooms_map[rid] = {"id": rid, "name": rname, "obstacles": []}

    if (
        pd.notna(row.get("x"))
        and pd.notna(row.get("y"))
        and pd.notna(row.get("w"))
        and pd.notna(row.get("h"))
        and pd.notna(row.get("type"))
    ):
      rooms_map[rid]["obstacles"].append({
          "x": int(row["x"]),
          "y": int(row["y"]),
          "w": int(row["w"]),
          "h": int(row["h"]),
          "type": str(row["type"]).strip(),
      })

  rooms_list = list(rooms_map.values())
  with open(output_path, "w", encoding="utf-8") as f:
    json.dump(rooms_list, f, ensure_ascii=False, indent=2)
  print(f"【成功】 シート「部屋」 -> {output_path} ({len(rooms_list)}部屋)")


def convert_excel_to_json():
  if not os.path.exists(TARGET_EXCEL):
    print(f"【エラー】 '{TARGET_EXCEL}' が見つかりません。同じフォルダにあるか確認してください。")
    return

  # 出力先フォルダ（data/）がなければ自動作成
  os.makedirs(OUTPUT_DIR, exist_ok=True)

  try:
    # 1つのExcelファイル内の全シートを読み込む
    sheets_dict = pd.read_excel(
        TARGET_EXCEL, sheet_name=None, header=HEADER_ROW)

    for sheet_name, json_filename in SHEET_MAPPING.items():
      if sheet_name in sheets_dict:
        df = sheets_dict[sheet_name]

        # 完全に空の行を削除し、id列が空（未入力行）のデータも除外
        df = df.dropna(how="all")
        if "id" in df.columns:
          df = df.dropna(subset=["id"])

        # 0件の空シートで既存JSONを消さないための安全装置
        if len(df) == 0:
          print(f"【スキップ】 シート「{sheet_name}」が空のため上書きをスキップしました")
          continue

        # 出力パス（例: data/weapons.json）
        output_path = os.path.join(OUTPUT_DIR, json_filename)

        if sheet_name == "部屋":
          convert_room_sheet(df, output_path)
        else:
          # JSONファイルとして出力
          df.to_json(output_path, orient="records", force_ascii=False, indent=2)
          print(f"【成功】 シート「{sheet_name}」 -> {output_path} ({len(df)}件)")
      else:
        print(f"【スキップ】 Excel内に「{sheet_name}」シートが見つかりませんでした")

  except Exception as e:
    print(f"【エラー】 変換中に問題が発生しました: {e}")


if __name__ == "__main__":
  convert_excel_to_json()
  input("\n処理が完了しました。Enterキーを押すと終了します。")
