import pygame


class Button:
    def __init__(self, rect, text):
        self.rect = pygame.Rect(rect)
        self.text = text

    def draw(self, screen, font, enabled=True):
        color = (75, 130, 200) if enabled else (90, 90, 90)
        pygame.draw.rect(screen, color, self.rect, border_radius=10)
        pygame.draw.rect(screen, (220, 220, 220), self.rect, 2, border_radius=10)
        text_surface = font.render(self.text, True, (245, 245, 245))
        screen.blit(text_surface, text_surface.get_rect(center=self.rect.center))

    def clicked(self, mouse_pos):
        return self.rect.collidepoint(mouse_pos)


class PuzzlePiece:
    def __init__(self, image, pos, piece_id, grid_pos, correct_pos, notch):
        self.base_image = image
        self.image = image
        self.rect = image.get_rect(topleft=pos)
        self.id = piece_id
        self.grid_pos = grid_pos
        self.correct_world_pos = pygame.Vector2(correct_pos)
        self.world_pos = pygame.Vector2(pos)
        self.notch = notch
        self.connected_pieces = set()
        self.dragging = False
        self.drag_anchor = pygame.Vector2(0, 0)
        self._scaled_cache = {1.0: self.base_image}
        self._current_zoom = 1.0
        self.mask = pygame.mask.from_surface(image)
        self._scaled_mask_cache = {1.0: self.mask}

    def add_connection(self, other_piece):
        self.connected_pieces.add(other_piece)
        other_piece.connected_pieces.add(self)

    def get_group(self):
        group = set()
        stack = [self]
        while stack:
            piece = stack.pop()
            if piece in group:
                continue
            group.add(piece)
            for linked in piece.connected_pieces:
                if linked not in group:
                    stack.append(linked)
        return group

    def move_group(self, dx, dy):
        for piece in self.get_group():
            piece.world_pos.x += dx
            piece.world_pos.y += dy

    def start_drag(self, world_x, world_y):
        self.dragging = True
        self.drag_anchor.x = self.world_pos.x - world_x
        self.drag_anchor.y = self.world_pos.y - world_y

    def drag(self, world_x, world_y):
        if not self.dragging:
            return
        new_x = world_x + self.drag_anchor.x
        new_y = world_y + self.drag_anchor.y
        self.move_group(new_x - self.world_pos.x, new_y - self.world_pos.y)

    def stop_drag(self):
        self.dragging = False

    def update_screen_state(self, zoom, camera_x, camera_y, build_area):
        self._current_zoom = max(0.2, zoom)
        scaled = self._scaled_cache.get(self._current_zoom)
        if scaled is None:
            width = max(1, int(self.base_image.get_width() * self._current_zoom))
            height = max(1, int(self.base_image.get_height() * self._current_zoom))
            scaled = pygame.transform.scale(self.base_image, (width, height))
            self._scaled_cache[self._current_zoom] = scaled
            self._scaled_mask_cache[self._current_zoom] = pygame.mask.from_surface(scaled)
        self.image = scaled
        self.mask = self._scaled_mask_cache.get(self._current_zoom, pygame.mask.from_surface(scaled))
        screen_x = build_area.x + (self.world_pos.x - camera_x) * self._current_zoom
        screen_y = build_area.y + (self.world_pos.y - camera_y) * self._current_zoom
        self.rect = self.image.get_rect(topleft=(screen_x, screen_y))

    def get_exposed_sides(self, grid_rows, grid_cols):
        """Стороны, на которых нужна обводка (нет стыка с соединённым соседом)."""
        col, row = self.grid_pos
        exposed = {"top": True, "bottom": True, "left": True, "right": True}
        for other in self.connected_pieces:
            ocol, orow = other.grid_pos
            if ocol == col and orow == row - 1:
                exposed["top"] = False
            elif ocol == col and orow == row + 1:
                exposed["bottom"] = False
            elif ocol == col - 1 and orow == row:
                exposed["left"] = False
            elif ocol == col + 1 and orow == row:
                exposed["right"] = False
        return exposed

    def _side_of_point(self, x, y):
        width, height = self.image.get_size()
        dist_top = y
        dist_bottom = height - y
        dist_left = x
        dist_right = width - x
        min_dist = min(dist_top, dist_bottom, dist_left, dist_right)
        if min_dist == dist_top:
            return "top"
        if min_dist == dist_bottom:
            return "bottom"
        if min_dist == dist_left:
            return "left"
        return "right"

    def draw_outline_exposed(self, screen, grid_rows, grid_cols, color=(255, 255, 255), width=2):
        """Обводка только на открытых сторонах (не на стыке с соседом в группе)."""
        exposed = self.get_exposed_sides(grid_rows, grid_cols)
        outline_points = self.mask.outline()
        if len(outline_points) < 2:
            return

        point_count = len(outline_points)
        for index in range(point_count):
            x1, y1 = outline_points[index]
            x2, y2 = outline_points[(index + 1) % point_count]
            side = self._side_of_point((x1 + x2) // 2, (y1 + y2) // 2)
            if not exposed[side]:
                continue
            pygame.draw.line(
                screen,
                color,
                (self.rect.x + x1, self.rect.y + y1),
                (self.rect.x + x2, self.rect.y + y2),
                width,
            )

    def draw(self, screen, grid_rows, grid_cols, outline_color=(255, 255, 255), outline_width=2):
        screen.blit(self.image, self.rect)
        self.draw_outline_exposed(screen, grid_rows, grid_cols, outline_color, outline_width)