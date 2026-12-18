SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60

WALL_THICKNESS = 48
DOOR_SIZE = 100
PLAYER_SIZE = 40
PLAYER_SPEED = 260

COLOR_BG = (30, 30, 35)
COLOR_FLOOR = (245, 245, 245)
COLOR_WALL = (150, 150, 160)
COLOR_DOOR = (25, 25, 30)
COLOR_PLAYER = (50, 120, 220)

ROOM_COLORS = {
    "entrance": (200, 240, 200),
    "boss": (245, 195, 195),
    "heal": (200, 245, 235),
    "treasure": (250, 240, 190),
    "monster": (235, 235, 245),
    "empty": (245, 245, 245),
}

DIRS = {
    "N": (0, -1),
    "S": (0, 1),
    "E": (1, 0),
    "W": (-1, 0),
}
OPPOSITE_DIR = {"N": "S", "S": "N", "E": "W", "W": "E"}

DEBUG_MODE = True
