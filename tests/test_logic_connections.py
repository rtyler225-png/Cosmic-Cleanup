import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame
import pygame_gui

import cosmic_cleanup.game as game_module
from cosmic_cleanup.game import Game, GameState, GravityWell, Hazard, Projectile
from cosmic_cleanup.ui import centered_panel, dashboard_layout, grid_rects, safe_area, vertical_stack


class LogicConnectionTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.game = Game()
        self.game.play_sound = lambda *_args, **_kwargs: None
        self.game.hazards.empty()
        self.game.projectiles.empty()
        self.game.debris.empty()
        self.game.gravity_wells.empty()
        self.game.all_sprites.empty()
        self.game.all_sprites.add(self.game.player)
        self.game.active_contract = {
            "type": "destroy_hazards",
            "title": "Hazard Control",
            "progress": 0,
            "target": 3,
            "xp": 0,
            "credits": 0,
        }

    def make_button_event(self, element):
        return pygame.event.Event(
            pygame.USEREVENT,
            {"user_type": pygame_gui.UI_BUTTON_PRESSED, "ui_element": element},
        )

    def make_hazard(self, x, y, *, asteroid=False, health=1):
        hazard = Hazard(difficulty="Normal", player=self.game.player)
        hazard.rect.center = (x, y)
        hazard.hitbox.center = hazard.rect.center
        hazard.exact_x = float(hazard.rect.x)
        hazard.exact_y = float(hazard.rect.y)
        hazard.is_asteroid = asteroid
        hazard.max_health = health
        hazard.health = health
        hazard.game = self.game
        self.game.hazards.add(hazard)
        self.game.all_sprites.add(hazard)
        return hazard

    def test_main_menu_does_not_route_to_upgrade_shop(self):
        buttons = [object() for _ in range(4)]
        self.game.ui_elements["main_menu"] = buttons
        self.game.state = GameState.MAIN_MENU

        self.game.process_ui_events(self.make_button_event(buttons[2]))

        self.assertEqual(self.game.state, GameState.OPTIONS)
        self.assertEqual(self.game.previous_state, GameState.MAIN_MENU)

    def test_options_back_returns_to_main_menu(self):
        self.game.state = GameState.MAIN_MENU
        self.game.push_state(GameState.OPTIONS, "test")

        self.game.go_back(GameState.MAIN_MENU, "test back")

        self.assertEqual(self.game.state, GameState.MAIN_MENU)
        self.assertIsNone(self.game.previous_state)

    def test_pause_options_back_returns_to_playing_context(self):
        buttons = [object() for _ in range(4)]
        self.game.ui_elements["pause_menu"] = buttons
        self.game.state = GameState.PLAYING
        self.game.is_paused = True

        self.game.process_ui_events(self.make_button_event(buttons[1]))

        self.assertEqual(self.game.state, GameState.OPTIONS)
        self.assertEqual(self.game.previous_state, GameState.PLAYING)
        self.assertTrue(self.game.resume_paused_after_menu)

        self.game.go_back(GameState.MAIN_MENU, "test back")

        self.assertEqual(self.game.state, GameState.PLAYING)

    def test_station_subscreen_back_returns_to_hub(self):
        self.game.state = GameState.HUB_STATION_MENU
        self.game.push_state(GameState.UPGRADE_SHOP, "test")

        self.game.go_back(GameState.MAIN_MENU, "test back")

        self.assertEqual(self.game.state, GameState.HUB_STATION_MENU)

    def test_inventory_crafting_back_returns_to_inventory(self):
        self.game.state = GameState.INVENTORY
        self.game.push_state(GameState.CRAFTING, "test")

        self.game.go_back(GameState.HUB_STATION_MENU, "test back")

        self.assertEqual(self.game.state, GameState.INVENTORY)

    def test_main_menu_start_clears_navigation(self):
        buttons = [object() for _ in range(4)]
        self.game.ui_elements["main_menu"] = buttons
        self.game.state = GameState.MAIN_MENU
        self.game.navigation_stack = [GameState.PLAYING, GameState.HUB_STATION_MENU]
        self.game.new_game = lambda: None

        self.game.process_ui_events(self.make_button_event(buttons[0]))

        self.assertEqual(self.game.state, GameState.PLAYING)
        self.assertEqual(self.game.navigation_stack, [])

    def test_repair_kit_consumes_item_and_restores_hull(self):
        self.game.player.max_health = 3
        self.game.player.health = 1
        self.game.player.inventory.slots[0] = {"type": "repair", "quantity": 2}

        used = self.game.use_inventory_item(0)

        self.assertTrue(used)
        self.assertEqual(self.game.player.health, 2)
        self.assertEqual(self.game.player.inventory.slots[0]["quantity"], 1)

    def test_explosive_projectile_damages_hazards_in_radius(self):
        primary = self.make_hazard(120, 100)
        nearby = self.make_hazard(138, 100)
        distant = self.make_hazard(250, 100)
        projectile = Projectile(120, 100, ammo_type="explosive", damage=1)
        projectile.rect.center = (120, 100)
        projectile.hitbox.center = projectile.rect.center
        projectile.explosion_radius = 35
        self.game.projectiles.add(projectile)

        self.assertTrue(self.game.check_projectile_hazard_collisions())

        self.assertFalse(primary.alive())
        self.assertFalse(nearby.alive())
        self.assertTrue(distant.alive())
        self.assertEqual(self.game.active_contract["progress"], 2)

    def test_piercing_projectile_can_destroy_two_hazards(self):
        first = self.make_hazard(100, 100)
        second = self.make_hazard(100, 100)
        projectile = Projectile(100, 100, ammo_type="piercing", damage=1)
        projectile.rect.center = (100, 100)
        projectile.hitbox.center = projectile.rect.center
        projectile.penetration = 2
        self.game.projectiles.add(projectile)

        self.assertTrue(self.game.check_projectile_hazard_collisions())

        self.assertFalse(first.alive())
        self.assertFalse(second.alive())
        self.assertFalse(projectile.alive())
        self.assertEqual(self.game.active_contract["progress"], 2)

    def test_gravity_well_hazard_destruction_counts_contract_progress(self):
        hazard = self.make_hazard(200, 200)
        well = GravityWell(200, 200, game=self.game)
        self.game.gravity_wells.add(well)
        self.game.all_sprites.add(well)

        self.game.apply_gravity_wells(1 / 60)

        self.assertFalse(hazard.alive())
        self.assertEqual(self.game.active_contract["progress"], 1)


class LayoutHelperTests(unittest.TestCase):
    def test_centered_panel_stays_inside_safe_area(self):
        area = safe_area(800, 600)
        panel = centered_panel(800, 600, 0.9, 0.84)

        self.assertTrue(area.contains(panel))
        self.assertGreaterEqual(panel.width, 360)
        self.assertGreaterEqual(panel.height, 320)

    def test_grid_rects_fit_requested_bounds(self):
        bounds = pygame.Rect(10, 20, 420, 260)
        rects = grid_rects(bounds, 8, 4, 8, aspect=0.88)

        self.assertEqual(len(rects), 8)
        for rect in rects:
            self.assertTrue(bounds.contains(rect))

    def test_vertical_stack_buttons_stay_inside_bounds(self):
        bounds = pygame.Rect(20, 30, 240, 280)
        rects = vertical_stack(bounds, 7, 48, 8, max_width=220, align="left")

        self.assertEqual(len(rects), 7)
        for rect in rects:
            self.assertTrue(bounds.contains(rect))

    def test_dashboard_layout_has_non_overlapping_regions(self):
        _metrics, shell, nav, content, footer = dashboard_layout(1024, 768)

        self.assertTrue(shell.contains(nav))
        self.assertTrue(shell.contains(content))
        self.assertTrue(shell.contains(footer))
        self.assertLess(nav.right, content.left)
        self.assertLess(content.bottom, footer.top)

    def test_skill_tree_nodes_do_not_overlap_at_common_sizes(self):
        original_width = game_module.SCREEN_WIDTH
        original_height = game_module.SCREEN_HEIGHT
        game = Game()
        try:
            for width, height in [(1024, 576), (1366, 768), (1600, 900), (2048, 1152)]:
                game_module.SCREEN_WIDTH = width
                game_module.SCREEN_HEIGHT = height
                _metrics, shell, _nav, content, _footer = dashboard_layout(width, height, width_ratio=0.92, height_ratio=0.86)
                tree_rect = game.get_dashboard_body(shell, content)
                button_width, button_height, gap = game.skill_tree_button_size(tree_rect)
                rects = game.skill_tree_node_rects(tree_rect, button_width, button_height, gap)

                self.assertEqual(set(rects), set(game.skills))
                for skill_id, rect in rects.items():
                    self.assertTrue(tree_rect.contains(rect), skill_id)

                items = list(rects.items())
                for index, (first_id, first_rect) in enumerate(items):
                    for second_id, second_rect in items[index + 1:]:
                        self.assertFalse(first_rect.colliderect(second_rect), f"{first_id} overlaps {second_id}")
        finally:
            game_module.SCREEN_WIDTH = original_width
            game_module.SCREEN_HEIGHT = original_height

    def test_main_menu_regions_do_not_overlap_at_common_sizes(self):
        original_width = game_module.SCREEN_WIDTH
        original_height = game_module.SCREEN_HEIGHT
        game = Game()
        try:
            for width, height in [(1024, 576), (1366, 768), (1600, 900), (2048, 1152)]:
                game_module.SCREEN_WIDTH = width
                game_module.SCREEN_HEIGHT = height
                _metrics, panel, logo, title, status, buttons, version = game.main_menu_layout()
                self.assertTrue(safe_area(width, height).contains(panel))
                self.assertLessEqual(logo.bottom, title.top)
                self.assertLess(title.bottom, status.top)
                self.assertLess(status.bottom, buttons.top)
                self.assertTrue(panel.contains(logo))
                self.assertTrue(panel.contains(title))
                self.assertTrue(panel.contains(status))
                self.assertTrue(panel.contains(buttons))
                self.assertTrue(safe_area(width, height).contains(version))
        finally:
            game_module.SCREEN_WIDTH = original_width
            game_module.SCREEN_HEIGHT = original_height

    def test_game_hud_panels_stay_inside_safe_area(self):
        original_width = game_module.SCREEN_WIDTH
        original_height = game_module.SCREEN_HEIGHT
        game = Game()
        try:
            for width, height in [(1024, 576), (1366, 768), (1600, 900), (2048, 1152)]:
                game_module.SCREEN_WIDTH = width
                game_module.SCREEN_HEIGHT = height
                _metrics, area, _bar_height, left, right = game.game_hud_layout()
                self.assertTrue(area.contains(left))
                self.assertTrue(area.contains(right))
                self.assertFalse(left.colliderect(right))
        finally:
            game_module.SCREEN_WIDTH = original_width
            game_module.SCREEN_HEIGHT = original_height


if __name__ == "__main__":
    unittest.main()
