# 画面設定
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60

# 部屋レイアウト（1部屋1画面）
WALL_THICKNESS = 48
DOOR_SIZE = 100
PLAYER_SIZE = 40
PLAYER_SPEED = 260  # ピクセル/秒

# 色設定
COLOR_BG = (30, 30, 35)
COLOR_FLOOR = (245, 245, 245)
COLOR_WALL = (150, 150, 160)
COLOR_DOOR = (25, 25, 30)
COLOR_PLAYER = (50, 120, 220)

# 部屋ごとのフロア色（デバッグ・視認用）
ROOM_COLORS = {
    "entrance": (200, 240, 200),  # 薄い緑
    "boss": (245, 195, 195),      # 薄い赤
    "heal": (200, 245, 235),      # 薄い水色
    "treasure": (250, 240, 190),  # 薄い黄色
    "monster": (235, 235, 245),   # 薄いグレー青
    "empty": (245, 245, 245),     # 白
}

# 方向の定義 (dx, dy) と逆方向
DIRS = {
    "N": (0, -1),
    "S": (0, 1),
    "E": (1, 0),
    "W": (-1, 0),
}
OPPOSITE_DIR = {"N": "S", "S": "N", "E": "W", "W": "E"}

# デバッグモード（True=デバッグ用、False=本番用）
DEBUG_MODE = True  # 提出時はここを False にするだけで本番モードへ一括切替
