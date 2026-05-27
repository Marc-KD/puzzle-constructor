import os
import random
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import pygame
from pygame.locals import MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION, QUIT, KEYDOWN, K_ESCAPE
from PIL import Image, UnidentifiedImageError

from models import Button, PuzzlePiece
from utils import BUILD_AREA, PANEL_AREA, SNAP_THRESHOLD, WINDOW_SIZE, image_processor

MIN_IMAGE_DIMENSION = 300
MIN_PIECE_DIMENSION = 30


def try_snap_piece(piece, pieces):
    snapped = False
    gx, gy = piece.grid_pos
    for other in pieces:
        if other is piece or other in piece.connected_pieces:
            continue
        ogx, ogy = other.grid_pos
        if abs(gx - ogx) + abs(gy - ogy) != 1:
            continue

        delta_x = other.world_pos.x - other.correct_world_pos.x
        delta_y = other.world_pos.y - other.correct_world_pos.y
        desired_piece_x = piece.correct_world_pos.x + delta_x
        desired_piece_y = piece.correct_world_pos.y + delta_y

        if (
            abs(piece.world_pos.x - desired_piece_x) <= SNAP_THRESHOLD
            and abs(piece.world_pos.y - desired_piece_y) <= SNAP_THRESHOLD
        ):
            dx = desired_piece_x - piece.world_pos.x
            dy = desired_piece_y - piece.world_pos.y
            piece.move_group(dx, dy)
            piece.add_connection(other)
            snapped = True
    return snapped


def try_snap_group(seed_piece, pieces):
    changed = True
    while changed:
        changed = False
        for piece in list(seed_piece.get_group()):
            if try_snap_piece(piece, pieces):
                changed = True


class PuzzleEngine:
    def __init__(self):
        self.selected_piece = None
        self.state = "menu"
        self.grid_count = 4
        self.image_path = None
        self.pieces = []
        self.play_area = pygame.Rect(40, 90, WINDOW_SIZE[0] - 80, WINDOW_SIZE[1] - 130)
        self.zoom = 1.0
        self.zoom_levels = [1.0, 2.0, 3.0]
        self.camera_x = 0.0
        self.camera_y = 0.0

    def validate_image(self, path, grid_count):
        try:
            with Image.open(path) as img:
                width, height = img.size
        except (FileNotFoundError, OSError, UnidentifiedImageError):
            return False, "Не удалось открыть файл изображения."

        if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
            return (
                False,
                f"Изображение слишком маленькое: минимум {MIN_IMAGE_DIMENSION}x{MIN_IMAGE_DIMENSION}px.",
            )

        if width // grid_count < MIN_PIECE_DIMENSION or height // grid_count < MIN_PIECE_DIMENSION:
            return (
                False,
                f"Для сетки {grid_count}x{grid_count} нужна картинка не меньше "
                f"{grid_count * MIN_PIECE_DIMENSION}x{grid_count * MIN_PIECE_DIMENSION}px.",
            )
        return True, ""

    def open_file_dialog(self):
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askopenfilename(
            title="Выберите изображение",
            filetypes=[
                ("Изображения", "*.png *.jpg *.jpeg *.bmp *.webp"),
                ("Все файлы", "*.*"),
            ],
        )
        if selected:
            ok, error = self.validate_image(selected, self.grid_count)
            self.image_path = selected
            if error:
                messagebox.showerror("Ошибка загрузки изображения", error, parent=root)
                self.image_path = None
        root.destroy()

    def start_game(self):
        if not self.image_path:
            return
        ok, error = self.validate_image(self.image_path, self.grid_count)
        if not ok:
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            messagebox.showerror("Невозможно начать игру", error, parent=root)
            root.destroy()
            return
        self.pieces = image_processor(
            self.image_path, (self.grid_count, self.grid_count), self.play_area, PuzzlePiece
        )
        for piece in self.pieces:
            piece.world_pos.x -= self.play_area.x
            piece.world_pos.y -= self.play_area.y
            piece.correct_world_pos.x -= self.play_area.x
            piece.correct_world_pos.y -= self.play_area.y
        self.zoom = 1.0
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.scatter_pieces_in_view()
        self.update_piece_views()
        self.state = "play"
        self.selected_piece = None

    def check_completion(self):
        if not self.pieces:
            return False
        return len(self.pieces[0].get_group()) == len(self.pieces)

    def reset_to_menu(self):
        self.state = "menu"
        self.selected_piece = None
        self.pieces = []

    def bring_group_to_front(self, piece):
        group = piece.get_group()
        tail = [p for p in self.pieces if p in group]
        self.pieces = [p for p in self.pieces if p not in group] + tail

    def screen_to_world(self, screen_x, screen_y):
        world_x = self.camera_x + (screen_x - self.play_area.x) / self.zoom
        world_y = self.camera_y + (screen_y - self.play_area.y) / self.zoom
        return world_x, world_y

    def update_piece_views(self):
        rounded_zoom = round(self.zoom, 2)
        for piece in self.pieces:
            piece.update_screen_state(rounded_zoom, self.camera_x, self.camera_y, self.play_area)

    def scatter_pieces_in_view(self):
        margin = 12
        view_width = self.play_area.width / self.zoom
        view_height = self.play_area.height / self.zoom
        for piece in self.pieces:
            width = piece.base_image.get_width()
            height = piece.base_image.get_height()
            lo_x = self.camera_x + margin
            hi_x = self.camera_x + view_width - width - margin
            lo_y = self.camera_y + margin
            hi_y = self.camera_y + view_height - height - margin
            if hi_x < lo_x:
                hi_x = lo_x
            if hi_y < lo_y:
                hi_y = lo_y
            piece.world_pos.x = random.uniform(lo_x * 50, hi_x)
            piece.world_pos.y = random.uniform(lo_y, hi_y)

    def zoom_at(self, screen_pos, factor):
        if not self.play_area.collidepoint(screen_pos):
            return

        old_zoom = self.zoom
        # Находим текущий индекс в списке зумов
        current_idx = min(range(len(self.zoom_levels)),
                          key=lambda i: abs(self.zoom_levels[i] - old_zoom))

        # Переключаемся на следующий/предыдущий уровень
        if factor > 1:  # Приближение
            new_idx = min(current_idx + 1, len(self.zoom_levels) - 1)
        else:  # Отдаление
            new_idx = max(current_idx - 1, 0)

        new_zoom = self.zoom_levels[new_idx]

        if abs(new_zoom - old_zoom) < 1e-6:
            return

        world_x, world_y = self.screen_to_world(screen_pos[0], screen_pos[1])
        self.zoom = new_zoom
        self.camera_x = world_x - (screen_pos[0] - self.play_area.x) / self.zoom
        self.camera_y = world_y - (screen_pos[1] - self.play_area.y) / self.zoom
        self.update_piece_views()

    def pan(self, delta_x, delta_y):
        self.camera_x -= delta_x / self.zoom
        self.camera_y -= delta_y / self.zoom
        self.update_piece_views()

class PuzzleGame:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode(WINDOW_SIZE)
        icon = pygame.image.load("icon.png")
        pygame.display.set_icon(icon)
        pygame.display.set_caption("Конструктор пазлов")
        self.clock = pygame.time.Clock()
        self.running = True
        self.big_font = pygame.font.Font(None, 44)
        self.font = pygame.font.Font(None, 30)
        self.small_font = pygame.font.Font(None, 24)

        self.load_button = Button((860, 130, 360, 56), "Выбрать изображение")
        self.start_button = Button((860, 330, 360, 56), "Начать игру")
        self.minus_button = Button((860, 250, 56, 56), "-")
        self.plus_button = Button((1164, 250, 56, 56), "+")
        self.engine = PuzzleEngine()
        self.panning = False
        self.last_pan_mouse = (0, 0)

    def handle_menu_events(self, event):
        if event.type != MOUSEBUTTONDOWN or event.button != 1:
            return
        mouse_pos = pygame.mouse.get_pos()
        if self.load_button.clicked(mouse_pos):
            self.engine.open_file_dialog()
        elif self.minus_button.clicked(mouse_pos):
            self.engine.grid_count = max(2, self.engine.grid_count - 1)
        elif self.plus_button.clicked(mouse_pos):
            self.engine.grid_count = min(8, self.engine.grid_count + 1)
        elif self.start_button.clicked(mouse_pos) and self.engine.image_path:
            self.engine.start_game()

    def handle_play_events(self, event):
        self.engine.update_piece_views()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.engine.reset_to_menu()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.running = False
            return

        if event.type == MOUSEBUTTONDOWN and event.button == 1:
            mouse_pos = pygame.mouse.get_pos()
            for piece in reversed(self.engine.pieces):
                if piece.rect.collidepoint(mouse_pos):
                    self.engine.selected_piece = piece
                    world_x, world_y = self.engine.screen_to_world(mouse_pos[0], mouse_pos[1])
                    piece.start_drag(world_x, world_y)
                    self.engine.bring_group_to_front(piece)
                    break
        elif event.type == MOUSEBUTTONDOWN and event.button == 3:
            mouse_pos = pygame.mouse.get_pos()
            if self.engine.play_area.collidepoint(mouse_pos):
                self.panning = True
                self.last_pan_mouse = mouse_pos
        elif event.type == MOUSEBUTTONDOWN and event.button in (4, 5):
            mouse_pos = pygame.mouse.get_pos()
            factor = 1.12 if event.button == 4 else 1 / 1.12
            self.engine.zoom_at(mouse_pos, factor)
        elif event.type == MOUSEBUTTONUP and event.button == 1 and self.engine.selected_piece:
            self.engine.selected_piece.stop_drag()
            try_snap_group(self.engine.selected_piece, self.engine.pieces)
            self.engine.selected_piece = None
            self.engine.update_piece_views()
        elif event.type == MOUSEBUTTONUP and event.button == 3:
            self.panning = False
        elif event.type == MOUSEMOTION and self.engine.selected_piece:
            mouse_pos = pygame.mouse.get_pos()
            world_x, world_y = self.engine.screen_to_world(mouse_pos[0], mouse_pos[1])
            self.engine.selected_piece.drag(world_x, world_y)
            self.engine.update_piece_views()
        elif event.type == MOUSEMOTION and self.panning:
            mouse_pos = pygame.mouse.get_pos()
            dx = mouse_pos[0] - self.last_pan_mouse[0]
            dy = mouse_pos[1] - self.last_pan_mouse[1]
            self.last_pan_mouse = mouse_pos
            self.engine.pan(dx, dy)

    def draw_menu(self):
        self.screen.fill((32, 34, 40))
        title = self.big_font.render("Конструктор пазлов", True, (235, 235, 235))
        self.screen.blit(title, (40, 26))
        hint1 = self.font.render("ESC: выход", True, (220, 220, 220))
        self.screen.blit(hint1, (WINDOW_SIZE[0] // 5 * 4, 10))
        pygame.draw.rect(self.screen, (53, 58, 66), BUILD_AREA, border_radius=10)
        pygame.draw.rect(self.screen, (130, 130, 130), BUILD_AREA, 2, border_radius=10)
        info2 = self.font.render("1) Выберите изображение 2) Укажите размер 3) 'Начать игру'", True, (190, 190, 190))
        self.screen.blit(info2, (70, 400))

        pygame.draw.rect(self.screen, (45, 48, 56), PANEL_AREA, border_radius=10)
        pygame.draw.rect(self.screen, (130, 130, 130), PANEL_AREA, 2, border_radius=10)
        self.load_button.draw(self.screen, self.font)
        self.start_button.draw(self.screen, self.font, enabled=self.engine.image_path is not None)
        self.minus_button.draw(self.screen, self.font)
        self.plus_button.draw(self.screen, self.font)

        pieces_label = self.font.render("Размер сетки пазла", True, (225, 225, 225))
        grid_label = self.big_font.render(f"{self.engine.grid_count} x {self.engine.grid_count}", True, (245, 245, 245))
        self.screen.blit(pieces_label, (860, 215))
        self.screen.blit(grid_label, grid_label.get_rect(center=(1040, 278)))

        path_text = self.small_font.render(
            f"Файл: {os.path.basename(self.engine.image_path) if self.engine.image_path else 'не выбран'}",
            True,
            (210, 210, 210),
        )
        self.screen.blit(path_text, (860, 200))

    def draw_play(self):
        self.screen.fill((44, 44, 44))
        play_area = self.engine.play_area
        pygame.draw.rect(self.screen, (56, 64, 72), play_area, border_radius=10)
        pygame.draw.rect(self.screen, (190, 190, 190), play_area, 2, border_radius=10)
        label = self.font.render("Колесо: масштаб", True, (220, 220, 220))
        self.screen.blit(label, (15, 10))
        hint = self.font.render("ПКМ: перемещение поля", True, (220, 220, 220))
        self.screen.blit(hint, (15, 38))
        hint2 = self.font.render("ESC: выход", True, (220, 220, 220))
        self.screen.blit(hint2, (WINDOW_SIZE[0] // 5 * 4, 10))

        self.engine.update_piece_views()
        self.screen.set_clip(play_area)

        grid_size = self.engine.grid_count
        for piece in self.engine.pieces:
            piece.draw(self.screen, grid_size, grid_size, (255, 255, 255), 2)

        self.screen.set_clip(None)

        if self.engine.check_completion():
            done_text = self.big_font.render("ПАЗЛ СОБРАН!", True, (70, 220, 70))
            self.screen.blit(done_text, done_text.get_rect(center=(WINDOW_SIZE[0] // 2, 40)))

    def run(self):
        while self.running:
            for event in pygame.event.get():
                if event.type == QUIT:
                    self.running = False
                elif event.type == KEYDOWN and event.key == K_ESCAPE:
                    if self.engine.state == "menu":
                        self.running = False
                    else:
                        self.engine.reset_to_menu()
                elif event.type == MOUSEBUTTONDOWN and event.button == 1 and self.engine.state == "menu":
                    self.handle_menu_events(event)
                elif self.engine.state == "play":
                    self.handle_play_events(event)

            if self.engine.state == "menu":
                self.draw_menu()
            else:
                self.draw_play()

            pygame.display.flip()
            self.clock.tick(60)

        pygame.quit()
        sys.exit()

