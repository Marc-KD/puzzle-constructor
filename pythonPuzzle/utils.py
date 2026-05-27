import random

import pygame
from PIL import Image, ImageDraw

WINDOW_SIZE = (1280, 820)
BUILD_AREA = pygame.Rect(40, 90, 760, 680)
PANEL_AREA = pygame.Rect(840, 90, 400, 680)
SNAP_THRESHOLD = 14


def fit_image_to_area(image, max_w, max_h):
    width, height = image.size
    if width == 0 or height == 0:
        return image
    scale = min(1.0, max_w / width, max_h / height)
    if scale >= 1.0:
        return image
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    resample_filter = getattr(Image, "LANCZOS", getattr(Image, "ANTIALIAS", Image.BICUBIC))
    return image.resize(new_size, resample_filter)


def create_edge_maps(cols, rows):
    style_count = 3
    horizontal_sign = [[random.choice([-1, 1]) for _ in range(cols - 1)] for _ in range(rows)]
    vertical_sign = [[random.choice([-1, 1]) for _ in range(cols)] for _ in range(rows - 1)]
    horizontal_style = [[random.randrange(style_count) for _ in range(cols - 1)] for _ in range(rows)]
    vertical_style = [[random.randrange(style_count) for _ in range(cols)] for _ in range(rows - 1)]
    return horizontal_sign, vertical_sign, horizontal_style, vertical_style


def edge_radii(tab, style_id, is_protrusion):
    base_profiles = (
        (0.78, 0.78),  # classic round
        (0.94, 0.62),  # wide / flat
        (0.64, 0.96),  # narrow / deep
    )
    base_rx, base_ry = base_profiles[style_id % len(base_profiles)]
    rx = max(2, int(tab * base_rx))
    ry = max(2, int(tab * base_ry))
    return rx, ry


def draw_notch_ellipse(draw, edge_x, edge_y, tab, value, style_id):
    if value == 0:
        return
    fill = 255 if value > 0 else 0
    rx, ry = edge_radii(tab, style_id, value > 0)
    draw.ellipse((edge_x - rx, edge_y - ry, edge_x + rx, edge_y + ry), fill=fill)


def create_piece_mask(piece_w, piece_h, notch, notch_style, tab):
    mask = Image.new("L", (piece_w + tab * 2, piece_h + tab * 2), 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle((tab, tab, tab + piece_w, tab + piece_h), fill=255)

    center_x = tab + piece_w // 2
    center_y = tab + piece_h // 2
    draw_notch_ellipse(draw, center_x, tab, tab, notch["top"], notch_style["top"])
    draw_notch_ellipse(draw, center_x, tab + piece_h, tab, notch["bottom"], notch_style["bottom"])
    draw_notch_ellipse(draw, tab, center_y, tab, notch["left"], notch_style["left"])
    draw_notch_ellipse(draw, tab + piece_w, center_y, tab, notch["right"], notch_style["right"])

    return mask



def pil_to_surface(image):
    mode = image.mode
    size = image.size
    data = image.tobytes()
    return pygame.image.fromstring(data, size, mode).convert_alpha()


def image_processor(image_path, grid_size, build_area, piece_cls):
    source = Image.open(image_path).convert("RGBA")
    max_w = build_area.width - 200
    max_h = build_area.height - 200
    fitted = fit_image_to_area(source, max_w, max_h)

    cols, rows = grid_size
    img_w, img_h = fitted.size
    piece_w = img_w // cols
    piece_h = img_h // rows
    fitted = fitted.crop((0, 0, piece_w * cols, piece_h * rows))

    tab = max(12, min(piece_w, piece_h) // 4)
    h_sign, v_sign, h_style, v_style = create_edge_maps(cols, rows)
    pieces = []

    start_x = build_area.x + (build_area.width - (piece_w * cols)) // 2 - tab
    start_y = build_area.y + (build_area.height - (piece_h * rows)) // 2 - tab

    piece_id = 0
    for row in range(rows):
        for col in range(cols):
            notch = {
                "top": 0 if row == 0 else -v_sign[row - 1][col],
                "bottom": 0 if row == rows - 1 else v_sign[row][col],
                "left": 0 if col == 0 else -h_sign[row][col - 1],
                "right": 0 if col == cols - 1 else h_sign[row][col],
            }
            notch_style = {
                "top": 0 if row == 0 else v_style[row - 1][col],
                "bottom": 0 if row == rows - 1 else v_style[row][col],
                "left": 0 if col == 0 else h_style[row][col - 1],
                "right": 0 if col == cols - 1 else h_style[row][col],
            }
            crop_box = (
                col * piece_w - tab,
                row * piece_h - tab,
                (col + 1) * piece_w + tab,
                (row + 1) * piece_h + tab,
            )
            piece_img = fitted.crop(crop_box)
            mask = create_piece_mask(piece_w, piece_h, notch, notch_style, tab)
            piece_img.putalpha(mask)
            piece_surface = pil_to_surface(piece_img)
            correct_pos = (start_x + col * piece_w, start_y + row * piece_h)

            pieces.append(
                piece_cls(
                    piece_surface,
                    correct_pos,
                    piece_id,
                    (col, row),
                    correct_pos,
                    tab,
                )
            )
            piece_id += 1
    return pieces

