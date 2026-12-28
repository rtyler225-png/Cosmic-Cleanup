import pygame
import sys
import random
import math
import time
import os
import json
import logging
import datetime
import functools
from enum import Enum
import pygame_gui

from .config import (
    DEFAULT_SCREEN_HEIGHT,
    DEFAULT_SCREEN_WIDTH,
    FPS,
    SAVE_SCHEMA_VERSION,
    TITLE,
    VERSION,
)
from .persistence import SAVE_FILE_NAME
from .paths import (
    IMAGE_DIR,
    MUSIC_DIR,
    PACKAGE_DIR,
    SOUND_DIR,
    log_dir,
    profiles_dir,
    settings_file,
)
from .ui import (
    PALETTE,
    action_bar,
    centered_panel,
    dashboard_layout,
    draw_box,
    draw_meter,
    fit_font_size,
    grid_rects,
    inset_rect,
    layout_metrics,
    safe_area,
    split_vertical,
    vertical_stack,
    wrap_text,
)

# Constants for UI - Editorial Dark Theme
UI_PADDING_PERCENT = 0.025  # 2.5% of screen dimension
UI_BORDER_WIDTH = 1
UI_PANEL_ALPHA = 232  # Transparency level for panels (0-255)

# UI Colors - restrained, functional, readable over the game scene
UI_BG_COLOR = PALETTE.panel
UI_BORDER_COLOR = PALETTE.border
UI_TITLE_COLOR = PALETTE.text
UI_TEXT_COLOR = PALETTE.text
UI_MUTED_COLOR = PALETTE.muted
UI_SUBTLE_COLOR = PALETTE.subtle
UI_HIGHLIGHT_COLOR = PALETTE.accent
UI_WARNING_COLOR = PALETTE.warning
UI_POSITIVE_COLOR = PALETTE.success
PAUSE_TITLE_COLOR = UI_TITLE_COLOR

FRAME_SCALE_CAP = 3.0
panel_surface_cache = {}
filled_surface_cache = {}


def get_frame_scale(dt=None):
    """Return a capped 60 FPS-relative frame scale for smoother motion."""
    if dt is None:
        return 1.0
    return max(0.0, min(FRAME_SCALE_CAP, float(dt) * FPS))


def get_filled_surface(width, height, color):
    """Return a cached translucent rectangle surface."""
    width = max(1, int(width))
    height = max(1, int(height))
    color = tuple(color)
    key = (width, height, color)
    surface = filled_surface_cache.get(key)
    if surface is None:
        if len(filled_surface_cache) > 256:
            filled_surface_cache.clear()
        surface = pygame.Surface((width, height), pygame.SRCALPHA)
        surface.fill(color)
        filled_surface_cache[key] = surface
    return surface

# Helper function to draw UI panels
def draw_panel(screen, x, y, width, height, title=None, title_size=20, gradient=False):
    """
    Draw a quiet editorial panel with optional title.

    Args:
        screen: The pygame surface to draw on
        x, y: Top-left coordinates of the panel
        width, height: Dimensions of the panel
        title: Optional title text to display at the top of the panel
        title_size: Font size for the title
        gradient: Whether to use a gradient background

    Returns:
        rect: The pygame.Rect of the panel
        content_y: The y-coordinate where content should start (below title if present)
    """
    x, y, width, height = int(x), int(y), max(1, int(width)), max(1, int(height))
    panel_rect = pygame.Rect(x, y, width, height)
    draw_box(
        screen,
        panel_rect,
        fill=PALETTE.panel_strong if gradient else UI_BG_COLOR,
        border=UI_BORDER_COLOR,
        border_width=UI_BORDER_WIDTH,
        radius=8,
        shadow=True,
    )

    padding = max(12, int(min(width, height) * UI_PADDING_PERCENT))
    content_y = y + padding

    if title:
        font = get_font(title_size)
        title_surf = font.render(title, True, UI_TITLE_COLOR)
        title_rect = title_surf.get_rect(center=(x + width // 2, y + padding + title_size // 2))
        screen.blit(title_surf, title_rect)
        divider_y = title_rect.bottom + max(8, padding // 2)
        pygame.draw.line(screen, PALETTE.border_soft, (x + padding, divider_y), (x + width - padding, divider_y), 1)
        content_y = title_rect.bottom + padding

    return panel_rect, content_y

# Helper function to draw status bars
def draw_status_bar(screen, x, y, width, height, percentage, color_scheme="default", label=None, label_size=16, show_percentage=False):
    """
    Draw a status bar with customizable appearance

    Args:
        screen: The pygame surface to draw on
        x, y: Top-left coordinates of the bar
        width, height: Dimensions of the bar
        percentage: Value between 0.0 and 1.0 representing fill level
        color_scheme: Color scheme to use ("default", "health", "fuel", "heat", "xp")
        label: Optional label to display next to the bar
        label_size: Font size for the label
        show_percentage: Whether to show the percentage value

    Returns:
        rect: The pygame.Rect of the entire bar
    """
    percentage = max(0, min(1, percentage))
    bar_rect = pygame.Rect(x, y, width, height)

    # Determine color based on color scheme
    if color_scheme == "health":
        color = PALETTE.success if percentage > 0.45 else PALETTE.warning if percentage > 0.2 else PALETTE.danger
    elif color_scheme == "fuel":
        color = PALETTE.accent if percentage > 0.35 else PALETTE.warning if percentage > 0.15 else PALETTE.danger
    elif color_scheme == "heat":
        color = PALETTE.danger if percentage > 0.72 else PALETTE.warning
    elif color_scheme == "xp":
        color = PALETTE.xp
    else:
        color = PALETTE.success if percentage > 0.6 else PALETTE.warning if percentage > 0.3 else PALETTE.danger

    draw_meter(screen, bar_rect, percentage, color, border=PALETTE.border_soft)

    # Draw label if provided
    if label:
        font = get_font(label_size)
        label_surf = font.render(label, True, UI_TEXT_COLOR)
        label_rect = label_surf.get_rect(right=x - 10, centery=y + height // 2)
        screen.blit(label_surf, label_rect)

    # Draw percentage if requested
    if show_percentage:
        percentage_text = f"{int(percentage * 100)}%"
        font = get_font(label_size)
        percentage_surf = font.render(percentage_text, True, UI_TEXT_COLOR)
        percentage_rect = percentage_surf.get_rect(center=(x + width // 2, y + height // 2))
        screen.blit(percentage_surf, percentage_rect)

    return bar_rect

# Skill tree node class for RPG progression
class Skill:
    def __init__(self, id, name, description, xp_cost, effects, prerequisites=None, x_pos=0, y_pos=0):
        self.id = id                      # Unique identifier for the skill
        self.name = name                  # Display name
        self.description = description    # Description of what the skill does
        self.xp_cost = xp_cost            # XP cost to unlock
        self.effects = effects            # Dictionary of effects (e.g., {"health": 1, "speed": 0.1})
        self.prerequisites = prerequisites or []  # List of skill IDs required before this can be unlocked
        self.unlocked = False             # Whether the player has unlocked this skill
        self.x_pos = x_pos                # X position in the skill tree UI (0-100%)
        self.y_pos = y_pos                # Y position in the skill tree UI (0-100%)

# Initialize pygame
pygame.init()
AUDIO_AVAILABLE = True
try:
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
    pygame.mixer.set_num_channels(16)  # Increase number of channels for more simultaneous sounds
except pygame.error as e:
    AUDIO_AVAILABLE = False
    logging.warning(f"Audio mixer unavailable; continuing without sound: {e}")

# Image cache to avoid loading the same image multiple times
image_cache = {}
scaled_image_cache = {}
font_cache = {}


def get_font(size):
    size = max(1, int(size))
    if size not in font_cache:
        font_cache[size] = pygame.font.Font(None, size)
    return font_cache[size]

# Mapping of deprecated asset names to new names
deprecated_assets = {
    'debris_white.png': 'debris_circuitboard.png',
    'debris_yellow.png': 'debris_fuelcannister.png',
    'debris_green.png': 'debris_ice.png'
}

def load_image(filename, scale=None):
    """Load an image from the assets directory and optionally scale it"""
    if scale and not isinstance(scale, tuple):
        # Round scale to 2 decimal places to prevent memory leak with continuous floats
        scale = round(scale, 2)
        
    scaled_key = (filename, scale)
    if scale and scaled_key in scaled_image_cache:
        return scaled_image_cache[scaled_key]

    # Check if the image is already in the cache
    if filename in image_cache:
        image = image_cache[filename]
        # Removed excessive cache hit logging
    else:
        # Check if the filename is deprecated
        new_filename = None
        if filename in deprecated_assets:
            new_filename = deprecated_assets[filename]
            logging.warning(f"DEPRECATED: Asset '{filename}' has been renamed to '{new_filename}'. Please update your code.")

        # Try to load the image (new name first if available)
        try:
            # If we have a new filename, try that first
            if new_filename:
                try:
                    filepath = IMAGE_DIR / new_filename
                    logging.debug(f"Loading renamed image: {filepath}")
                    image = pygame.image.load(str(filepath)).convert_alpha()
                    # Add to cache (using the original filename for backward compatibility)
                    image_cache[filename] = register_cached_surface(image, ("asset", filename))
                    logging.debug(f"Added renamed image to cache: {new_filename} (as {filename})")
                    # Also cache with the new filename
                    image_cache[new_filename] = image
                except (pygame.error, FileNotFoundError):
                    # If the new name fails, fall back to the original name (which will likely fail too)
                    logging.warning(f"Could not load renamed asset '{new_filename}', falling back to '{filename}'")
                    filepath = IMAGE_DIR / filename
                    image = pygame.image.load(str(filepath)).convert_alpha()
                    image_cache[filename] = register_cached_surface(image, ("asset", filename))
            else:
                # No deprecated mapping, load normally
                filepath = IMAGE_DIR / filename
                logging.debug(f"Loading image: {filepath}")
                image = pygame.image.load(str(filepath)).convert_alpha()
                # Add to cache
                image_cache[filename] = register_cached_surface(image, ("asset", filename))
                logging.debug(f"Added image to cache: {filename}")
        except (pygame.error, FileNotFoundError) as e:
            logging.error(f"Could not load image: {filepath} - Error: {str(e)}")
            # Create a placeholder image
            image = pygame.Surface((50, 50), pygame.SRCALPHA)
            pygame.draw.rect(image, (255, 0, 255), image.get_rect(), 2)  # Magenta outline
            pygame.draw.line(image, (255, 0, 255), (0, 0), (50, 50), 2)
            pygame.draw.line(image, (255, 0, 255), (0, 50), (50, 0), 2)

    # Scale the image if requested
    if scale:
        if isinstance(scale, tuple):
            # Scale to specific dimensions
            image = pygame.transform.smoothscale(image, scale)
            logging.debug(f"Scaled image {filename} to dimensions: {scale}")
        else:
            # Scale by a factor
            size = image.get_rect().size
            new_size = (max(1, int(size[0] * scale)), max(1, int(size[1] * scale)))
            image = pygame.transform.smoothscale(image, new_size)
            logging.debug(f"Scaled image {filename} by factor {scale} to {new_size}")
        scaled_image_cache[scaled_key] = register_cached_surface(image, ("scaled_asset", filename, scale))

    return image

surface_cache_keys = {}
rotated_image_cache = {}
resized_image_cache = {}
MAX_TRANSFORM_CACHE_ENTRIES = 512


def register_cached_surface(surface, key):
    """Mark asset-backed surfaces as safe for shared transform caching."""
    surface_cache_keys[id(surface)] = key
    return surface


def get_surface_cache_key(surface):
    return surface_cache_keys.get(id(surface))


def get_rotated_image(image, angle):
    """Return a rotated image, caching only reusable asset-backed surfaces."""
    angle_int = int(angle) % 360
    source_key = get_surface_cache_key(image)
    if source_key is None:
        return pygame.transform.rotate(image, angle_int)

    cache_key = (source_key, angle_int)
    rotated = rotated_image_cache.get(cache_key)
    if rotated is None:
        if len(rotated_image_cache) > MAX_TRANSFORM_CACHE_ENTRIES:
            rotated_image_cache.clear()
        rotated = pygame.transform.rotate(image, angle_int)
        rotated_image_cache[cache_key] = rotated
    return rotated


def get_scaled_image(image, width, height):
    """Return a scaled image, caching only reusable asset-backed surfaces."""
    width_int = max(1, int(width))
    height_int = max(1, int(height))
    source_key = get_surface_cache_key(image)
    if source_key is None:
        return pygame.transform.smoothscale(image, (width_int, height_int))

    cache_key = (source_key, width_int, height_int)
    scaled = resized_image_cache.get(cache_key)
    if scaled is None:
        if len(resized_image_cache) > MAX_TRANSFORM_CACHE_ENTRIES:
            resized_image_cache.clear()
        scaled = pygame.transform.smoothscale(image, (width_int, height_int))
        resized_image_cache[cache_key] = scaled
    return scaled

def setup_logging():
    """Set up enhanced logging configuration with specialized loggers and log rotation"""
    logs_dir = log_dir()
    logs_dir.mkdir(parents=True, exist_ok=True)

    # Create a timestamp for the log filename
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = logs_dir / f"cosmic_cleanup_{timestamp}.log"

    # Create a separate performance log file
    perf_log_file = logs_dir / f"performance_{timestamp}.log"

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # Create specialized loggers for different categories
    player_logger = logging.getLogger('cosmic.player')
    entity_logger = logging.getLogger('cosmic.entity')
    system_logger = logging.getLogger('cosmic.system')
    error_logger = logging.getLogger('cosmic.error')
    dev_logger = logging.getLogger('cosmic.dev')

    # Create new specialized loggers for recommended categories
    perf_logger = logging.getLogger('cosmic.performance')
    collision_logger = logging.getLogger('cosmic.collision')
    asset_logger = logging.getLogger('cosmic.asset')
    input_logger = logging.getLogger('cosmic.input')
    gc_logger = logging.getLogger('cosmic.gc')

    # Set default levels for specialized loggers
    player_logger.setLevel(logging.INFO)
    entity_logger.setLevel(logging.DEBUG)
    system_logger.setLevel(logging.INFO)
    error_logger.setLevel(logging.WARNING)
    dev_logger.setLevel(logging.DEBUG)

    # Set levels for new loggers
    perf_logger.setLevel(logging.INFO)
    collision_logger.setLevel(logging.INFO)
    asset_logger.setLevel(logging.INFO)
    input_logger.setLevel(logging.DEBUG)
    gc_logger.setLevel(logging.DEBUG)

    # Create rotating file handler for INFO and above messages
    from logging.handlers import RotatingFileHandler
    file_handler = RotatingFileHandler(
        str(log_file),
        maxBytes=5*1024*1024,  # 5MB max file size
        backupCount=3          # Keep 3 backup files
    )
    file_handler.setLevel(logging.INFO)

    # Create a separate performance log file handler
    perf_file_handler = RotatingFileHandler(
        str(perf_log_file),
        maxBytes=10*1024*1024,  # 10MB max file size
        backupCount=5           # Keep 5 backup files
    )
    perf_file_handler.setLevel(logging.DEBUG)

    # Create console handler with a higher log level
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)  # Only WARNING and above to console

    # Create detailed formatter with logger name
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # Create a more detailed formatter for performance logs with millisecond precision
    perf_formatter = logging.Formatter('%(asctime)s.%(msecs)03d - %(name)s - %(levelname)s - %(message)s', 
                                      datefmt='%Y-%m-%d %H:%M:%S')
    perf_file_handler.setFormatter(perf_formatter)

    # Add the handlers to the root logger
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # Add performance handler only to performance logger
    perf_logger.addHandler(perf_file_handler)

    system_logger.info("Logging system initialized with specialized loggers")
    return str(log_file)

def log_system_info():
    """Log system and game configuration information"""
    system_logger = logging.getLogger('cosmic.system')
    system_logger.info(f"{TITLE} started - Version: {VERSION}")
    system_logger.info(f"Screen resolution: {SCREEN_WIDTH}x{SCREEN_HEIGHT}")
    system_logger.info(f"FPS setting: {FPS}")
    system_logger.info(f"OS: {os.name}")
    system_logger.info(f"Python version: {sys.version.split()[0]}")

    # Log additional system information if available
    try:
        import platform
        system_logger.info(f"Platform: {platform.platform()}")
        system_logger.info(f"Processor: {platform.processor()}")

        # Log more detailed system info
        import psutil
        memory = psutil.virtual_memory()
        system_logger.info(f"Total memory: {memory.total / (1024**3):.2f} GB")
        system_logger.info(f"Available memory: {memory.available / (1024**3):.2f} GB")
        system_logger.info(f"CPU count: {psutil.cpu_count()}")
        system_logger.info(f"CPU frequency: {psutil.cpu_freq()}")

        # Log GPU info if available
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            for i, gpu in enumerate(gpus):
                system_logger.info(f"GPU {i}: {gpu.name}, Memory: {gpu.memoryTotal} MB")
        except (ImportError, Exception) as e:
            system_logger.info(f"GPU information not available: {str(e)}")

    except ImportError as e:
        system_logger.warning(f"Could not import modules for detailed system info: {str(e)}")

def log_performance_metrics(game, force=False):
    """Log detailed performance metrics

    Args:
        game: Game instance to get performance data from
        force: If True, log regardless of time since last log
    """
    perf_logger = logging.getLogger('cosmic.performance')
    current_time = time.time()

    # Only log every 10 seconds unless forced
    if not force and hasattr(game, 'last_perf_log_time') and current_time - game.last_perf_log_time < 10:
        return

    game.last_perf_log_time = current_time

    # Log FPS information
    current_fps = game.clock.get_fps()
    avg_fps = sum(game.fps_values) / max(1, len(game.fps_values))
    min_fps = min(game.fps_values) if game.fps_values else 0
    max_fps = max(game.fps_values) if game.fps_values else 0

    perf_logger.info(f"FPS | Current: {current_fps:.1f} | Avg: {avg_fps:.1f} | Min: {min_fps:.1f} | Max: {max_fps:.1f}")

    # Log if FPS drops below target
    if current_fps < FPS * 0.9:  # If FPS is less than 90% of target
        perf_logger.warning(f"FPS dropped to {current_fps:.1f}, below target {FPS}")

    # Log memory usage
    try:
        import psutil
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()

        # Log memory usage in MB
        perf_logger.info(f"Memory | RSS: {memory_info.rss / (1024**2):.2f} MB | VMS: {memory_info.vms / (1024**2):.2f} MB")

        # Log CPU usage
        cpu_percent = process.cpu_percent(interval=None)
        perf_logger.info(f"CPU | Usage: {cpu_percent:.1f}%")

        # Log GPU usage if available
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            for i, gpu in enumerate(gpus):
                perf_logger.info(f"GPU {i} | Load: {gpu.load*100:.1f}% | Memory: {gpu.memoryUsed} MB / {gpu.memoryTotal} MB")
        except (ImportError, Exception):
            pass

    except (ImportError, Exception) as e:
        perf_logger.warning(f"Could not log detailed performance metrics: {str(e)}")

    # Log game object counts
    entity_counts = {
        "debris": len(game.debris) if hasattr(game, 'debris') else 0,
        "hazards": len(game.hazards) if hasattr(game, 'hazards') else 0,
        "power_ups": len(game.power_ups) if hasattr(game, 'power_ups') else 0,
        "projectiles": len(game.projectiles) if hasattr(game, 'projectiles') else 0,
        "total": len(game.all_sprites) if hasattr(game, 'all_sprites') else 0
    }

    perf_logger.info(f"Entities | Total: {entity_counts['total']} | Debris: {entity_counts['debris']} | " +
                    f"Hazards: {entity_counts['hazards']} | PowerUps: {entity_counts['power_ups']} | " +
                    f"Projectiles: {entity_counts['projectiles']}")

    # Log frame timing if available
    if hasattr(game, 'frame_time'):
        perf_logger.info(f"Frame time: {game.frame_time:.2f} ms")

    # Log periodic summary every minute
    if not hasattr(game, 'last_summary_time') or current_time - game.last_summary_time >= 60:
        game.last_summary_time = current_time

        # Create a summary of performance over the last minute
        perf_logger.info("===== PERFORMANCE SUMMARY =====")
        perf_logger.info(f"Session duration: {int(current_time - game.start_time)} seconds")
        perf_logger.info(f"Average FPS: {avg_fps:.1f}")
        perf_logger.info(f"FPS stability: {max_fps - min_fps:.1f} variation")

        # Add more summary metrics as needed
        perf_logger.info("===============================")

def log_technical_optimizations():
    """Log garbage collection events and other technical optimizations"""
    gc_logger = logging.getLogger('cosmic.gc')
    gc_duration = 0

    # Log garbage collection statistics
    try:
        import gc

        gc_start_time = time.time()
        collected = 0
        gc_duration = (time.time() - gc_start_time) * 1000  # Convert to milliseconds

        # Get garbage collection stats
        gc_stats = gc.get_stats()

        # Log garbage collection results
        gc_logger.info(f"GC | Counts: {gc.get_count()} | Forced collection skipped | Duration: {gc_duration:.2f} ms")

        # Log detailed GC stats if available
        if gc_stats:
            for i, stats in enumerate(gc_stats):
                gc_logger.debug(f"GC Gen {i} | Collections: {stats['collections']} | Collected: {stats['collected']} | Uncollectable: {stats['uncollectable']}")

        # Log objects tracked by garbage collector
        gc_objects = len(gc.get_objects())
        gc_logger.debug(f"GC Objects tracked: {gc_objects}")

        # Check for uncollectable garbage
        garbage = gc.garbage
        if garbage:
            gc_logger.warning(f"Uncollectable garbage: {len(garbage)} objects")

    except (ImportError, Exception) as e:
        gc_logger.warning(f"Could not log garbage collection stats: {str(e)}")

    # Log Python memory allocator stats if available
    try:
        import sys
        if hasattr(sys, 'getallocatedblocks'):
            allocated_blocks = sys.getallocatedblocks()
            gc_logger.debug(f"Python allocated blocks: {allocated_blocks}")
    except Exception as e:
        gc_logger.debug(f"Could not get Python allocator stats: {str(e)}")

    # Log thread information
    try:
        import threading
        active_threads = threading.active_count()
        current_thread = threading.current_thread().name
        gc_logger.debug(f"Threads | Active: {active_threads} | Current: {current_thread}")
    except Exception as e:
        gc_logger.debug(f"Could not log thread information: {str(e)}")

    return gc_duration  # Return the GC duration for performance tracking

def set_log_level(level_name):
    """Set logging level from in-game options menu

    Args:
        level_name (str): Name of the log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    try:
        level = getattr(logging, level_name.upper())
        logging.getLogger().setLevel(level)
        logging.getLogger('cosmic.system').info(f"Log level changed to {level_name}")

        # Update all specialized loggers
        if level_name.upper() == "DEBUG":
            # In debug mode, enable all loggers
            logging.getLogger('cosmic.player').setLevel(logging.DEBUG)
            logging.getLogger('cosmic.entity').setLevel(logging.DEBUG)
            logging.getLogger('cosmic.system').setLevel(logging.DEBUG)
            logging.getLogger('cosmic.error').setLevel(logging.DEBUG)
            logging.getLogger('cosmic.dev').setLevel(logging.DEBUG)
        elif level_name.upper() == "INFO":
            # In info mode, set appropriate levels
            logging.getLogger('cosmic.player').setLevel(logging.INFO)
            logging.getLogger('cosmic.entity').setLevel(logging.DEBUG)
            logging.getLogger('cosmic.system').setLevel(logging.INFO)
            logging.getLogger('cosmic.error').setLevel(logging.WARNING)
            logging.getLogger('cosmic.dev').setLevel(logging.DEBUG)
        else:
            # In higher levels, reduce verbosity
            logging.getLogger('cosmic.player').setLevel(level)
            logging.getLogger('cosmic.entity').setLevel(level)
            logging.getLogger('cosmic.system').setLevel(level)
            logging.getLogger('cosmic.error').setLevel(level)
            logging.getLogger('cosmic.dev').setLevel(level)
    except (AttributeError, TypeError):
        logging.getLogger('cosmic.error').error(f"Invalid log level: {level_name}")
        return False
    return True

# Initialize logging
log_file = setup_logging()
logging.info("Starting Cosmic Cleanup game")

# Logging optimization notes:
# 1. Changed default log level from DEBUG to INFO to reduce log file size
# 2. Removed excessive cache hit logging in load_image function
# 3. Removed per-frame collision check logging in the game loop
# 4. Removed per-frame hub station interaction logging
# These changes significantly reduce log file size while maintaining important information

# Game constants
SCREEN_WIDTH = DEFAULT_SCREEN_WIDTH
SCREEN_HEIGHT = DEFAULT_SCREEN_HEIGHT
WHITE = PALETTE.text
BLACK = PALETTE.page
RED = PALETTE.danger
GREEN = PALETTE.success
BLUE = PALETTE.xp
YELLOW = PALETTE.credit
PURPLE = (148, 132, 190)
DARK_BLUE = (18, 21, 29)
CYAN = PALETTE.accent
ORANGE = PALETTE.warning
GRAY = PALETTE.subtle
DARK_GRAY = (25, 29, 39)
LIGHT_GRAY = PALETTE.muted
LIGHT_BLUE = (162, 178, 211)

# Component types and their base values
COMPONENTS = {
    'metal_scraps': {'value': 5, 'image': 'component_metal.png'},
    'polymer_fragments': {'value': 3, 'image': 'component_polymer.png'},
    'energy_cells': {'value': 8, 'image': 'component_energy.png'},
    'rare_elements': {'value': 20, 'image': 'component_rare.png'}
}

# Game states
class GameState(Enum):
    MAIN_MENU = 1
    OPTIONS = 2
    TUTORIAL = 4
    PLAYING = 5
    GAME_OVER = 6
    UPGRADE_SHOP = 7
    PROFILE_SELECT = 8
    HUB_STATION_MENU = 9
    SKILL_TREE = 10
    INVENTORY = 11
    SELL_INVENTORY = 12
    CRAFTING = 13

# Log system information now that constants are defined
log_system_info()

# Button class for menu elements
class Button:
    def __init__(self, x, y, width, height, text, font_size=36, color=None, hover_color=None, text_color=None, action=None):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.font_size = font_size
        self.color = color or PALETTE.card
        self.hover_color = hover_color or PALETTE.card_hover
        self.text_color = text_color or PALETTE.text
        self.action = action
        self.is_hovered = False
        self.base_font_size = font_size
        # Calculate if text needs adjustment
        self._adjust_text_if_needed()

    def _adjust_text_if_needed(self):
        """Check if text fits in button and adjust font size if needed"""
        # Create a temporary font to measure text width
        self.font_size = self.base_font_size
        font = get_font(self.font_size)
        text_width = font.size(self.text)[0]

        # If text is too wide for button (with some padding)
        if text_width > self.rect.width - 20:
            # Reduce font size until text fits
            adjusted_font_size = self.font_size
            while text_width > self.rect.width - 20 and adjusted_font_size > 16:  # Don't go below 16pt
                adjusted_font_size -= 2
                font = get_font(adjusted_font_size)
                text_width = font.size(self.text)[0]

            self.font_size = adjusted_font_size

    def set_text(self, text):
        """Update button text and adjust font size if needed"""
        self.text = text
        self._adjust_text_if_needed()

    def draw(self, screen):
        # Determine button colors based on hover state
        if self.is_hovered:
            current_color = self.hover_color
            border_color = PALETTE.accent
            txt_color = (255, 255, 255)
        else:
            current_color = self.color
            border_color = PALETTE.border
            txt_color = self.text_color

        draw_box(screen, self.rect, fill=current_color, border=border_color, border_width=1, radius=6)

        # Draw button text
        font = get_font(self.font_size)
        text_surface = font.render(self.text, True, txt_color)
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)

    def update(self, mouse_pos):
        # Check if mouse is hovering over button
        self.is_hovered = self.rect.collidepoint(mouse_pos)

    def check_click(self, mouse_pos, mouse_click):
        # Check if button was clicked
        if self.rect.collidepoint(mouse_pos) and mouse_click:
            if self.action:
                return self.action
            return True
        return False

# Player class
class Inventory:
    def __init__(self, max_slots=8, max_stack=100):
        self.slots = [None] * max_slots  # 8 inventory slots
        self.max_stack = max_stack  # Maximum stack size of 100

    def add_item(self, item_type, quantity=1):
        """Add an item to the inventory, returns True if successful, False if inventory is full"""
        # First try to stack with existing items of the same type
        for i, slot in enumerate(self.slots):
            if slot and slot['type'] == item_type and slot['quantity'] < self.max_stack:
                # Can stack with existing item
                space_available = self.max_stack - slot['quantity']
                amount_to_add = min(quantity, space_available)
                self.slots[i]['quantity'] += amount_to_add
                quantity -= amount_to_add
                if quantity <= 0:
                    return True

        # If we still have items to add, find an empty slot
        for i, slot in enumerate(self.slots):
            if slot is None:
                # Empty slot found
                amount_to_add = min(quantity, self.max_stack)
                self.slots[i] = {'type': item_type, 'quantity': amount_to_add}
                quantity -= amount_to_add
                if quantity <= 0:
                    return True

        # If we get here, we couldn't add all items
        return quantity <= 0

    def remove_item(self, slot_index, quantity=1):
        """Remove items from a specific slot"""
        if 0 <= slot_index < len(self.slots) and self.slots[slot_index]:
            self.slots[slot_index]['quantity'] -= quantity
            if self.slots[slot_index]['quantity'] <= 0:
                self.slots[slot_index] = None
            return True
        return False

    def get_item_count(self, item_type):
        """Get the total count of a specific item type across all slots"""
        return sum(slot['quantity'] for slot in self.slots if slot is not None and slot['type'] == item_type)

class Player(pygame.sprite.Sprite):
    def __init__(self):
        super().__init__()
        # Load the player ship image
        self.base_image = load_image('player_ship.png', scale=0.1)  # Scale down if needed
        self.width = self.base_image.get_width()
        self.height = self.base_image.get_height()

        # Create initial image
        self.image = self.base_image.copy()
        self.original_image = self.image.copy()

        # Create a rect based on the image
        self.rect = self.image.get_rect()
        # Create a smaller hitbox (80% of the original size)
        self.hitbox = self.rect.inflate(-int(self.width * 0.2), -int(self.height * 0.2))
        self.rect.centerx = SCREEN_WIDTH // 2
        self.rect.centery = SCREEN_HEIGHT // 2  # Start in the center of the screen
        self.sync_exact_position()

        # 0g inertia movement system
        self.angle = 0  # Ship rotation angle (0 = facing up)
        self.velocity_x = 0  # X velocity component
        self.velocity_y = 0  # Y velocity component
        self.forward_thrust = 0.2  # Forward thrust power
        self.reverse_thrust = 0.1  # Reverse thrust power (weaker than forward)
        self.rotation_speed = 3  # Rotation speed in degrees
        self.max_velocity = 5  # Maximum velocity

        # Keep base_speed for compatibility with power-ups
        self.base_speed = 5
        self.speed = self.base_speed

        self.max_health = 3
        self.health = self.max_health
        self.base_vacuum_range = 20  # Base range for collecting debris
        self.vacuum_range = self.base_vacuum_range
        self.damaged = False
        self.damage_time = 0
        self.damage_duration = 0.5  # seconds
        self.invincible = False
        self.invincible_time = 0
        self.invincible_duration = 2.0  # seconds of invincibility after taking damage
        self.last_ignored_damage_log_time = 0

        # Fuel system
        self.max_fuel = 100.0
        self.fuel = self.max_fuel
        self.base_fuel_depletion_rate = 1.0  # Base units per second (when not thrusting)
        self.thrust_fuel_depletion_rate = 3.0  # Additional depletion when thrusting
        self.fuel_warning_threshold = 25.0  # 25% fuel remaining

        # Engine heat system
        self.engine_heat = 0.0  # Current heat level (0-100)
        self.max_engine_heat = 100.0
        self.heat_increase_rate = 10.0  # Heat increase per second when thrusting
        self.heat_decrease_rate = 5.0  # Heat decrease per second when not thrusting
        self.is_thrusting = False  # Track if player is currently thrusting
        self.is_reverse_thrusting = False  # Track if player is currently reverse thrusting

        # Animation variables
        self.engine_flicker = 0
        self.last_update = pygame.time.get_ticks()
        self.animation_speed = 100  # milliseconds between animation frames

        # Combo system variables
        self.combo_count = 0
        self.combo_timer = 0
        self.combo_timeout = 1.5  # seconds to maintain combo
        self.last_debris_time = 0

        # Power-up states
        self.shield_active = False
        self.vacuum_active = False
        self.shield_end_time = 0
        self.vacuum_end_time = 0

        # Dictionary to track active power-ups and their remaining durations
        self.active_power_ups = {}

        # Shooting variables
        self.can_shoot = True
        self.shoot_cooldown = 0.3  # seconds between shots
        self.last_shot_time = 0
        self.projectile_cost = 1  # Cost in points to fire a projectile

        # Emergency boost variables
        self.can_boost = True
        self.is_boosting = False
        self.boost_thrust = 0.6  # 3x the normal forward thrust
        self.boost_duration = 0.5  # seconds the boost lasts
        self.boost_cooldown = 3.0  # seconds between boosts
        self.last_boost_time = 0
        self.boost_end_time = 0
        self.boost_heat_increase = 20.0  # Additional heat when boosting
        self.boost_fuel_depletion = 5.0  # Additional fuel consumption when boosting
        self.is_drift_braking = False
        self.drift_brake_strength = 0.94
        self.drift_brake_response_rate = 2.8
        self.drift_brake_release_rate = 4.5
        self.drift_brake_min_speed = 0.05
        self.drift_brake_charge = 0.0
        self.drift_brake_load = 0.0
        self.drift_brake_heat_rate = 14.0
        self.drift_brake_fuel_rate = 3.5

        # Default difficulty (will be updated by Game class)
        self.difficulty = "Normal"

        # Add inventory
        self.inventory = Inventory(max_slots=8, max_stack=100)

        # Components and crafting system
        self.components = {
            'metal_scraps': 0,
            'polymer_fragments': 0,
            'energy_cells': 0,
            'rare_elements': 0
        }

        # Ammo system
        self.ammo = {
            'basic': 10,  # Start with some basic ammo
            'explosive': 0,
            'piercing': 0
        }
        self.ammo_types = {
            'basic': {'components': {'metal_scraps': 1}, 'damage': 1},
            'explosive': {'components': {'metal_scraps': 1, 'energy_cells': 1}, 'damage': 2, 'radius': 30},
            'piercing': {'components': {'metal_scraps': 2, 'rare_elements': 0.5}, 'damage': 1.5, 'penetration': 2}
        }
        self.current_ammo_type = 'basic'

    def sync_exact_position(self):
        """Keep sub-pixel motion state aligned with the current sprite center."""
        self.exact_center_x = float(self.rect.centerx)
        self.exact_center_y = float(self.rect.centery)
        if hasattr(self, 'hitbox'):
            self.hitbox.center = self.rect.center
        self._last_rect_center = self.rect.center

    def _create_shield_surface(self):
        """Create a shield surface for the ship"""
        # Create a new surface for the shield
        shield_surface = pygame.Surface(
            (self.width + 20, self.height + 20), 
            pygame.SRCALPHA
        )
        # Draw shield circle
        pygame.draw.circle(
            shield_surface, 
            CYAN, 
            (shield_surface.get_width() // 2, shield_surface.get_height() // 2), 
            max(self.width, self.height) // 2 + 5, 
            2
        )
        return shield_surface

    def create_ship_image(self, main_color):
        """Apply color tint and effects to the ship image"""
        # Start with the base image
        self.image = self.base_image.copy()

        # Apply color tint based on power-ups
        if main_color != BLUE:  # Only tint if not the default color
            # Create a colored overlay
            overlay = pygame.Surface(self.image.get_size(), pygame.SRCALPHA)
            overlay.fill((main_color[0], main_color[1], main_color[2], 100))  # Semi-transparent color
            self.image.blit(overlay, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        # If shield is active, draw shield bubble
        if self.shield_active:
            # Create shield surface
            shield_surface = self._create_shield_surface()

            # Center the shield on the ship
            shield_rect = shield_surface.get_rect(center=self.image.get_rect().center)
            # Create a new image with the shield
            new_image = pygame.Surface((max(self.width, shield_rect.width + 10), 
                                      max(self.height, shield_rect.height + 10)), 
                                      pygame.SRCALPHA)
            # Position the ship in the center of the new image
            ship_pos = ((new_image.get_width() - self.image.get_width()) // 2,
                      (new_image.get_height() - self.image.get_height()) // 2)
            new_image.blit(self.image, ship_pos)
            # Position the shield in the center of the new image
            shield_pos = ((new_image.get_width() - shield_surface.get_width()) // 2,
                        (new_image.get_height() - shield_surface.get_height()) // 2)
            new_image.blit(shield_surface, shield_pos)
            self.image = new_image

            # Update hitbox to match the new image size, but keep it smaller
            # Note: We don't make the hitbox larger with the shield, as that would make collisions unfair
            old_center = self.hitbox.center
            self.hitbox = self.rect.inflate(-int(self.width * 0.2), -int(self.height * 0.2))
            self.hitbox.center = old_center

    def update(self, dt=None):
        if getattr(self, '_last_rect_center', self.rect.center) != self.rect.center:
            self.sync_exact_position()

        # Get keyboard input
        keys = pygame.key.get_pressed()
        time_since_last_frame = dt if dt is not None else 1 / FPS
        frame_scale = get_frame_scale(time_since_last_frame)

        # Store the old angle to check if rotation is needed
        old_angle = self.angle

        # Rotation controls (A/D keys)
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.angle = (self.angle + self.rotation_speed * frame_scale) % 360
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.angle = (self.angle - self.rotation_speed * frame_scale) % 360

        # Reset per-frame thrusting flags
        self.is_thrusting = False
        self.is_reverse_thrusting = False
        self.is_drift_braking = False
        self.drift_brake_load = 0.0

        # Check boost status
        current_time = time.time()

        # Check if boost is active and should end
        if self.is_boosting and current_time > self.boost_end_time:
            self.is_boosting = False
            # Update appearance to remove boost effect
            self.update_appearance()

        # Check if boost cooldown has ended
        if not self.can_boost and current_time - self.last_boost_time > self.boost_cooldown:
            self.can_boost = True

        # Emergency boost control (Shift key)
        if (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and self.can_boost and not self.is_boosting and self.fuel > 10:
            # Activate boost
            self.can_boost = False
            self.is_boosting = True
            self.last_boost_time = current_time
            self.boost_end_time = current_time + self.boost_duration
            # Update appearance to show boost effect
            self.update_appearance()

            # Apply boost thrust in the direction the ship is facing
            angle_rad = math.radians(self.angle)
            self.velocity_x -= math.sin(angle_rad) * self.boost_thrust
            self.velocity_y -= math.cos(angle_rad) * self.boost_thrust

            # Increase engine heat from boost
            self.engine_heat += self.boost_heat_increase
            if self.engine_heat > self.max_engine_heat:
                self.engine_heat = self.max_engine_heat

            # Consume extra fuel for boost
            self.fuel -= self.boost_fuel_depletion
            if self.fuel < 0:
                self.fuel = 0

        # Thrust controls (W/S keys)
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            # Apply forward thrust in the direction the ship is facing
            angle_rad = math.radians(self.angle)
            self.velocity_x -= math.sin(angle_rad) * self.forward_thrust * frame_scale
            self.velocity_y -= math.cos(angle_rad) * self.forward_thrust * frame_scale
            self.is_thrusting = True  # Set thrusting flag
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            # Apply reverse thrust (weaker than forward)
            angle_rad = math.radians(self.angle)
            self.velocity_x += math.sin(angle_rad) * self.reverse_thrust * frame_scale
            self.velocity_y += math.cos(angle_rad) * self.reverse_thrust * frame_scale
            self.is_reverse_thrusting = True  # Set reverse thrusting flag
            # Note: Reverse thrust doesn't increase engine heat

        wants_drift_brake = keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]
        current_speed = math.sqrt(self.velocity_x**2 + self.velocity_y**2)

        if wants_drift_brake:
            self.drift_brake_charge = min(
                1.0,
                self.drift_brake_charge + self.drift_brake_response_rate * time_since_last_frame
            )
        else:
            self.drift_brake_charge = max(
                0.0,
                self.drift_brake_charge - self.drift_brake_release_rate * time_since_last_frame
            )

        if (
            wants_drift_brake
            and self.drift_brake_charge > 0
            and current_speed > self.drift_brake_min_speed
            and self.fuel > 0
            and self.engine_heat < self.max_engine_heat
        ):
            effective_brake_strength = 1.0 - ((1.0 - self.drift_brake_strength) * self.drift_brake_charge)
            braking_factor = effective_brake_strength ** max(1.0, frame_scale)
            speed_before_brake = current_speed
            self.velocity_x *= braking_factor
            self.velocity_y *= braking_factor
            speed_after_brake = math.sqrt(self.velocity_x**2 + self.velocity_y**2)
            speed_removed = max(0.0, speed_before_brake - speed_after_brake)
            self.drift_brake_load = min(1.0, speed_removed / max(0.1, self.max_velocity * time_since_last_frame))
            self.is_drift_braking = self.drift_brake_load > 0

        # Calculate the player's facing direction vector
        angle_rad = math.radians(self.angle)
        facing_x = -math.sin(angle_rad)  # Negative because of how the angle is defined
        facing_y = -math.cos(angle_rad)

        # Calculate the dot product of velocity and facing direction
        # This gives us the component of velocity in the direction the player is facing
        velocity_in_facing_direction = self.velocity_x * facing_x + self.velocity_y * facing_y

        # If moving in reverse, limit to 40% of max speed
        if velocity_in_facing_direction < 0:
            if abs(velocity_in_facing_direction) > (self.max_velocity * 0.4):
                scale_factor = (self.max_velocity * 0.4) / abs(velocity_in_facing_direction)
                self.velocity_x *= scale_factor
                self.velocity_y *= scale_factor

        # Cap velocity to maximum speed
        velocity_magnitude = math.sqrt(self.velocity_x**2 + self.velocity_y**2)
        if velocity_magnitude > self.max_velocity:
            scale_factor = self.max_velocity / velocity_magnitude
            self.velocity_x *= scale_factor
            self.velocity_y *= scale_factor

        # Update position based on velocity (inertia)
        self.exact_center_x += self.velocity_x * frame_scale
        self.exact_center_y += self.velocity_y * frame_scale
        self.rect.centerx = int(round(self.exact_center_x))
        self.rect.centery = int(round(self.exact_center_y))

        # Only rotate the ship image if the angle has changed
        if old_angle != self.angle or self.image is None:
            self.image = get_rotated_image(self.original_image, self.angle)
            # Keep the center position after rotation
            old_center = self.rect.center
            self.rect = self.image.get_rect()
            self.rect.center = old_center
            self.exact_center_x = float(old_center[0])
            self.exact_center_y = float(old_center[1])

        # Check for shooting input (space bar)
        # Note: The actual projectile creation is handled in the Game class
        # This just returns whether the player wants to shoot
        shoot_requested = False
        if keys[pygame.K_SPACE]:
            shoot_requested = True

        # No screen wrapping - camera will follow the player instead

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center
        self._last_rect_center = self.rect.center

        # Check if invincibility should end
        if self.invincible:
            if time.time() - self.invincible_time > self.invincible_duration:
                self.invincible = False
            else:
                # Update appearance regularly when invincible to show flashing effect
                self.update_appearance()

        # Update engine heat based on thrusting
        current_time = time.time()

        if self.is_thrusting:
            # Increase engine heat when thrusting
            self.engine_heat += self.heat_increase_rate * time_since_last_frame
            # Cap heat at maximum
            if self.engine_heat > self.max_engine_heat:
                self.engine_heat = self.max_engine_heat
        elif self.is_drift_braking:
            self.engine_heat += self.drift_brake_heat_rate * self.drift_brake_load * time_since_last_frame
            if self.engine_heat > self.max_engine_heat:
                self.engine_heat = self.max_engine_heat
        else:
            # Decrease engine heat when not thrusting
            self.engine_heat -= self.heat_decrease_rate * time_since_last_frame
            # Ensure heat doesn't go below 0
            if self.engine_heat < 0:
                self.engine_heat = 0

        # Calculate heat factor (0.0 to 1.0) for fuel consumption
        heat_factor = self.engine_heat / self.max_engine_heat

        # Deplete fuel based on thrusting and engine heat
        fuel_depletion = 0  # Initialize to 0 instead of base rate

        # Only apply base depletion when thrusting, reverse thrusting, or on hard/cosmic difficulty when idling
        if self.is_thrusting:
            # Base depletion when thrusting
            fuel_depletion = self.base_fuel_depletion_rate

            # Add thrust depletion with heat multiplier
            # As engines get hotter, they use more fuel (up to 2x at max heat)
            heat_multiplier = 1.0 + heat_factor
            fuel_depletion += self.thrust_fuel_depletion_rate * heat_multiplier
        elif self.is_reverse_thrusting:
            # Reverse thrust uses less fuel (proportional to thrust power)
            reverse_factor = self.reverse_thrust / self.forward_thrust
            fuel_depletion = self.base_fuel_depletion_rate * reverse_factor
            fuel_depletion += self.thrust_fuel_depletion_rate * reverse_factor
        elif self.is_drift_braking:
            heat_multiplier = 1.0 + (heat_factor * 0.5)
            fuel_depletion = self.drift_brake_fuel_rate * self.drift_brake_load * heat_multiplier
        elif self.difficulty == "Hard" or self.difficulty == "Cosmic":
            # Small amount of fuel used when idling on hard/cosmic difficulties
            fuel_depletion = self.base_fuel_depletion_rate * 0.3  # 30% of base rate

        self.fuel -= fuel_depletion * time_since_last_frame

        # Ensure fuel doesn't go below 0
        if self.fuel < 0:
            self.fuel = 0
            # Game over when fuel runs out
            # This will be checked in the Game class

        # Check for combo timeout
        if self.combo_count > 0 and current_time - self.last_debris_time > self.combo_timeout:
            self.combo_count = 0  # Reset combo if timeout

        # Check for power-up expiration

        # Clear the active_power_ups dictionary
        self.active_power_ups = {}

        # Shield power-up
        if self.shield_active:
            if current_time > self.shield_end_time:
                self.shield_active = False
                self.update_appearance()
            else:
                # Add to active power-ups with remaining duration
                remaining_duration = self.shield_end_time - current_time
                self.active_power_ups["shield"] = remaining_duration

        # Vacuum power-up
        if self.vacuum_active:
            if current_time > self.vacuum_end_time:
                self.vacuum_active = False
                self.vacuum_range = self.base_vacuum_range
                self.update_appearance()
            else:
                # Add to active power-ups with remaining duration
                remaining_duration = self.vacuum_end_time - current_time
                self.active_power_ups["vacuum"] = remaining_duration

        # Handle engine animation
        now = pygame.time.get_ticks()
        if now - self.last_update > self.animation_speed:
            self.last_update = now
            # Cycle engine flicker between 0 and 4
            self.engine_flicker = (self.engine_flicker + 1) % 5

            # Only update appearance if not damaged
            if not self.damaged:
                self.update_appearance()

        # Handle damage visual effect
        if self.damaged:
            # Flash red when damaged
            if (pygame.time.get_ticks() / 100) % 2 == 0:
                # Create a red-tinted version of the ship
                self.image = self.base_image.copy()
                # Apply red tint
                red_overlay = pygame.Surface(self.image.get_size(), pygame.SRCALPHA)
                red_overlay.fill((255, 0, 0, 150))  # Semi-transparent red
                self.image.blit(red_overlay, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

                # Add shield if active
                if self.shield_active:
                    # Create shield surface using helper method
                    shield_surface = self._create_shield_surface()

                    # Center the shield on the ship
                    shield_rect = shield_surface.get_rect(center=self.image.get_rect().center)
                    # Create a new image with the shield
                    new_image = pygame.Surface((max(self.width, shield_rect.width + 10), 
                                              max(self.height, shield_rect.height + 10)), 
                                              pygame.SRCALPHA)
                    # Position the ship in the center of the new image
                    ship_pos = ((new_image.get_width() - self.image.get_width()) // 2,
                              (new_image.get_height() - self.image.get_height()) // 2)
                    new_image.blit(self.image, ship_pos)
                    # Position the shield in the center of the new image
                    shield_pos = ((new_image.get_width() - shield_surface.get_width()) // 2,
                                (new_image.get_height() - shield_surface.get_height()) // 2)
                    new_image.blit(shield_surface, shield_pos)
                    self.image = new_image
            else:
                # Use normal appearance
                self.update_appearance()

            # Reset damage state after duration
            if time.time() - self.damage_time > self.damage_duration:
                self.damaged = False
                self.update_appearance()

        # Return whether shooting was requested
        return shoot_requested

    def take_damage(self, amount=1, log_ignored=True):
        # Get player logger
        player_logger = logging.getLogger('cosmic.player')

        # If shield is active, don't take damage
        if self.shield_active:
            player_logger.info(f"DAMAGE_BLOCKED | Shield: Active | Pos: ({self.rect.centerx}, {self.rect.centery})")
            self.shield_active = False
            self.update_appearance()
            return False

        # If player is invincible, don't take damage
        if self.invincible:
            now = time.time()
            if log_ignored and now - self.last_ignored_damage_log_time >= 0.5:
                self.last_ignored_damage_log_time = now
                player_logger.info(f"DAMAGE_IGNORED | Invincible: True | Pos: ({self.rect.centerx}, {self.rect.centery})")
            return False

        self.health = max(0, self.health - max(0, int(amount)))
        self.damaged = True
        self.damage_time = time.time()

        # Set invincibility
        self.invincible = True
        self.invincible_time = time.time()

        # Log damage event with context
        player_logger.info(
            f"DAMAGE_TAKEN | Health: {self.health}/{self.max_health} | "
            f"Pos: ({self.rect.centerx}, {self.rect.centery}) | Fuel: {self.fuel:.1f}"
        )
        return True

    # Engine glow animation is now handled by the sprite image

    def update_appearance(self):
        """Update player appearance based on active power-ups and states"""
        # Choose the main color based on active power-ups and states
        if self.is_boosting:
            main_color = RED  # Red for emergency boost
        elif self.shield_active:
            main_color = CYAN  # Cyan for shield
        elif self.vacuum_active:
            main_color = ORANGE  # Orange for vacuum range
        else:
            main_color = BLUE  # Default blue

        # Apply the color and effects to the ship image
        self.create_ship_image(main_color)

        # Add visual effect for invincibility (flashing)
        if self.invincible:
            # Make the ship flash by alternating transparency
            current_time = time.time()
            if int(current_time * 10) % 2 == 0:  # Flash 5 times per second
                # Create a semi-transparent white overlay
                overlay = pygame.Surface(self.image.get_size(), pygame.SRCALPHA)
                overlay.fill((255, 255, 255, 100))  # Semi-transparent white
                self.image.blit(overlay, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        # Store a copy of the base image with power-up effects but without rotation
        # This will be used as the base for rotation in the update method
        self.original_image = self.image.copy()

        # Apply rotation to the image if needed
        if self.angle != 0:
            self.image = get_rotated_image(self.original_image, self.angle)
            # Keep the center position after rotation
            old_center = self.rect.center
            self.rect = self.image.get_rect()
            self.rect.center = old_center
            self.exact_center_x = float(old_center[0])
            self.exact_center_y = float(old_center[1])
            self._last_rect_center = self.rect.center

    def activate_power_up(self, power_type, duration):
        # Get player logger
        player_logger = logging.getLogger('cosmic.player')

        # Activate a power-up effect
        if power_type == "shield":
            self.shield_active = True
            self.shield_end_time = time.time() + duration
            # Add to active power-ups dictionary
            self.active_power_ups[power_type] = duration
            player_logger.info(f"POWERUP_ACTIVATED | Type: Shield | Duration: {duration:.1f}s | Pos: ({self.rect.centerx}, {self.rect.centery})")
        elif power_type == "vacuum":
            self.vacuum_active = True
            self.vacuum_range = self.base_vacuum_range * 2  # Double vacuum range
            self.vacuum_end_time = time.time() + duration
            # Add to active power-ups dictionary
            self.active_power_ups[power_type] = duration
            player_logger.info(f"POWERUP_ACTIVATED | Type: Vacuum | Duration: {duration:.1f}s | Range: {self.vacuum_range:.1f} | Pos: ({self.rect.centerx}, {self.rect.centery})")
        else:
            player_logger.warning(f"POWERUP_UNKNOWN | Type: {power_type} | Duration: {duration:.1f}s | Pos: ({self.rect.centerx}, {self.rect.centery})")

        # Update appearance immediately
        self.update_appearance()

    def refill_fuel(self, amount):
        """Refill the player's fuel by the specified amount"""
        # Get player logger
        player_logger = logging.getLogger('cosmic.player')

        # Log fuel before refill
        old_fuel = self.fuel

        self.fuel += amount
        # Ensure fuel doesn't exceed maximum
        if self.fuel > self.max_fuel:
            self.fuel = self.max_fuel

        # Log fuel change
        actual_amount = self.fuel - old_fuel
        player_logger.info(f"FUEL_REFILL | Amount: {actual_amount:.1f} | New Level: {self.fuel:.1f}/{self.max_fuel} | Pos: ({self.rect.centerx}, {self.rect.centery})")

    def shoot(self):
        """Create a projectile if the player can shoot and has ammo"""
        # Get player logger
        player_logger = logging.getLogger('cosmic.player')

        current_time = time.time()

        # Check if cooldown has passed and player has ammo
        if current_time - self.last_shot_time > self.shoot_cooldown and self.ammo[self.current_ammo_type] > 0:
            # Reset cooldown
            self.last_shot_time = current_time

            # Consume ammo
            self.ammo[self.current_ammo_type] -= 1

            # Create and return a new projectile with properties based on ammo type
            ammo_properties = self.ammo_types[self.current_ammo_type]
            projectile = Projectile(
                self.rect.centerx, 
                self.rect.centery, 
                self.angle,
                damage=ammo_properties['damage'],
                ammo_type=self.current_ammo_type
            )

            # Log weapon usage
            player_logger.info(f"WEAPON_FIRED | Type: {self.current_ammo_type} | Angle: {self.angle} | " +
                              f"Ammo Left: {self.ammo[self.current_ammo_type]} | Pos: ({self.rect.centerx}, {self.rect.centery})")

            return projectile
        else:
            # Log failed shot attempt
            if current_time - self.last_shot_time <= self.shoot_cooldown:
                player_logger.debug(f"WEAPON_COOLDOWN | Type: {self.current_ammo_type} | " +
                                  f"Cooldown: {self.shoot_cooldown - (current_time - self.last_shot_time):.2f}s")
            elif self.ammo[self.current_ammo_type] <= 0:
                player_logger.debug(f"WEAPON_NO_AMMO | Type: {self.current_ammo_type}")

        return None

# Debris class
class Debris(pygame.sprite.Sprite):
    # Define debris types with their properties
    DEBRIS_TYPES = [
        {
            'name': 'satellite',
            'image': 'debris_circuitboard.png',
            'value': 15,
            'speed_range': (0.2, 0.8),
            'scale_range': (0.05, 0.08),
            'components': {'metal_scraps': 3, 'polymer_fragments': 1, 'rare_elements': 0.1}
        },
        {
            'name': 'fuel_tank',
            'image': 'debris_fuelcannister.png',
            'value': 0,
            'speed_range': (0.1, 0.6),
            'scale_range': (0.05, 0.07),
            'components': {'energy_cells': 2}
        },
        {
            'name': 'space_junk',
            'image': 'debris_ice.png',
            'value': 10,
            'speed_range': (0.3, 0.7),
            'scale_range': (0.06, 0.09),
            'components': {'polymer_fragments': 3, 'metal_scraps': 1}
        },
        {
            'name': 'iron_refinery',
            'image': 'debris_ironrefinery.png',
            'value': 30,
            'speed_range': (0.2, 0.6),
            'scale_range': (0.06, 0.08),
            'components': {'metal_scraps': 5, 'rare_elements': 0.2}
        },
        {
            'name': 'meteorite_iron',
            'image': 'debris_ironrefinery.png',
            'value': 50,
            'speed_range': (0.1, 0.4),
            'scale_range': (0.04, 0.06),
            'components': {'metal_scraps': 2, 'rare_elements': 3}
        }
    ]

    def __init__(self, player=None, difficulty="Normal"):
        super().__init__()
        self.difficulty = difficulty

        if self.difficulty == "Easy":
            weights = [0.15, 0.25, 0.3, 0.3, 0.0]
        elif self.difficulty == "Hard":
            weights = [0.4, 0.3, 0.2, 0.1, 0.0]
        elif self.difficulty == "Cosmic":
            weights = [0.5, 0.3, 0.1, 0.1, 0.0]
        elif self.difficulty == "DEV":
            weights = [0.1, 0.1, 0.2, 0.4, 0.2]
        else:
            weights = [0.25, 0.25, 0.25, 0.25, 0.0]

        debris_index = random.choices(range(len(self.DEBRIS_TYPES)), weights=weights, k=1)[0]
        self.debris_type = self.DEBRIS_TYPES[debris_index]

        self.scale = random.uniform(*self.debris_type['scale_range'])
        self.value = self.debris_type['value']

        base_speed_range = self.debris_type['speed_range']
        if self.difficulty == "Easy":
            speed_range = (base_speed_range[0] * 0.8, base_speed_range[1] * 0.8)
        elif self.difficulty == "Hard":
            speed_range = (base_speed_range[0] * 1.2, base_speed_range[1] * 1.2)
        elif self.difficulty == "Cosmic":
            speed_range = (base_speed_range[0] * 1.5, base_speed_range[1] * 1.5)
        elif self.difficulty == "DEV":
            speed_range = (base_speed_range[0] * 0.6, base_speed_range[1] * 0.6)
        else:
            speed_range = base_speed_range

        # Random velocity for floating in space (both x and y directions)
        speed = random.uniform(*speed_range)
        angle = random.uniform(0, 2 * math.pi)  # Random direction
        self.velocity_x = math.cos(angle) * speed
        self.velocity_y = math.sin(angle) * speed

        self.rotation = random.uniform(0, 360)  # Random initial rotation
        self.rotation_speed = random.uniform(-1, 1)  # Slower rotation for space floating

        # Load the image
        self.original_image = load_image(self.debris_type['image'], scale=self.scale)
        self.image = self.original_image.copy()

        # Set up rect and hitbox
        self.rect = self.image.get_rect()
        # Create a smaller hitbox (80% of the original size)
        self.hitbox = self.rect.inflate(-int(self.rect.width * 0.2), -int(self.rect.height * 0.2))

        # Set position outside player's view
        if player:
            # Define the visible area around the player (screen dimensions)
            visible_margin = 100  # Extra margin beyond screen edges
            min_x = player.rect.centerx - SCREEN_WIDTH//2 - visible_margin
            max_x = player.rect.centerx + SCREEN_WIDTH//2 + visible_margin
            min_y = player.rect.centery - SCREEN_HEIGHT//2 - visible_margin
            max_y = player.rect.centery + SCREEN_HEIGHT//2 + visible_margin

            # Calculate player's forward direction based on angle
            player_angle_rad = math.radians(player.angle)
            forward_x = math.cos(player_angle_rad)
            forward_y = -math.sin(player_angle_rad)  # Negative because y increases downward in pygame

            # Choose a side to spawn from (0: top, 1: right, 2: bottom, 3: left)
            side = random.randint(0, 3)

            # Flag to check if we need to retry positioning
            valid_position = False
            max_attempts = 5
            attempts = 0

            while not valid_position and attempts < max_attempts:
                if side == 0:  # Top
                    self.rect.x = random.randint(min_x, max_x)
                    self.rect.y = min_y - self.rect.height
                elif side == 1:  # Right
                    self.rect.x = max_x
                    self.rect.y = random.randint(min_y, max_y)
                elif side == 2:  # Bottom
                    self.rect.x = random.randint(min_x, max_x)
                    self.rect.y = max_y
                else:  # Left
                    self.rect.x = min_x - self.rect.width
                    self.rect.y = random.randint(min_y, max_y)

                # Check if the debris is in front of the player
                # Calculate vector from player to debris
                to_debris_x = self.rect.centerx - player.rect.centerx
                to_debris_y = self.rect.centery - player.rect.centery

                # Normalize the vector
                distance = math.sqrt(to_debris_x**2 + to_debris_y**2)
                if distance > 0:
                    to_debris_x /= distance
                    to_debris_y /= distance

                # Calculate dot product to determine if debris is in front of player
                dot_product = to_debris_x * forward_x + to_debris_y * forward_y

                # If dot product is positive, debris is in front of player
                # Also check if it's too close to the player's path
                if dot_product > 0.7:  # Debris is in front of player within ~45 degree cone
                    # Try another side
                    side = (side + 1) % 4
                    attempts += 1
                else:
                    valid_position = True

            # If we couldn't find a valid position after max attempts, just use the last position
        else:
            # Fallback to random position if player not provided
            self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
            self.rect.y = random.randint(0, SCREEN_HEIGHT - self.rect.height)

        # Store exact position for smooth movement
        self.exact_x = float(self.rect.x)
        self.exact_y = float(self.rect.y)

        # Add a creation timestamp for age-based management
        self.creation_time = pygame.time.get_ticks()

    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        # Update position based on velocity (floating in space)
        self.exact_x += self.velocity_x * frame_scale
        self.exact_y += self.velocity_y * frame_scale
        self.rect.x = int(self.exact_x)
        self.rect.y = int(self.exact_y)

        # Rotate the debris
        self.rotation = (self.rotation + self.rotation_speed * frame_scale) % 360
        self.image = get_rotated_image(self.original_image, self.rotation)

        # Keep the center position
        old_center = self.rect.center
        self.rect = self.image.get_rect()
        self.rect.center = old_center

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center

        # Check if this debris should be despawned
        # Use the game reference that was set during creation
        if hasattr(self, 'game') and self.game and hasattr(self.game, 'player') and self.game.player:
            player = self.game.player

            # Calculate distance to player
            dx = self.rect.centerx - player.rect.centerx
            dy = self.rect.centery - player.rect.centery
            distance_squared = dx*dx + dy*dy

            # Define maximum distance based on screen size and level
            # Higher levels allow debris to exist further away
            base_max_distance = max(SCREEN_WIDTH, SCREEN_HEIGHT) * 2
            level_factor = 1.0 + (self.game.level * 0.1)  # 10% increase per level
            max_distance_squared = (base_max_distance * level_factor) ** 2

            # Check if debris is too far from player
            if distance_squared > max_distance_squared:
                self.kill()
                return

            # Check if debris has been alive for too long
            current_time = pygame.time.get_ticks()
            max_lifetime = 60000 + (self.game.level * 5000)  # 60 seconds + 5 seconds per level
            if current_time - self.creation_time > max_lifetime:
                # Only despawn if it's far enough from the player
                # This prevents debris from suddenly disappearing in front of the player
                min_despawn_distance = SCREEN_WIDTH // 2
                if distance_squared > (min_despawn_distance ** 2):
                    self.kill()
                    return

# Hazard class
class Hazard(pygame.sprite.Sprite):
    # Define hazard types with their properties
    HAZARD_TYPES = [
        {
            'name': 'meteor',
            'image': 'hazard_meteor.png',
            'speed_range': (0.3, 0.9),  # Slower speed for floating in space
            'behavior': 'floating',  # Changed to floating behavior
            'scale_range': (0.07, 0.1)
        },
        {
            'name': 'space_mine',
            'image': 'hazard_mine.png',
            'speed_range': (0.2, 0.7),  # Slower speed for floating in space
            'behavior': 'pulsing',  # Changed to pulsing behavior
            'scale_range': (0.06, 0.09)
        }
    ]

    def __init__(self, difficulty="Normal", player=None):
        super().__init__()
        # Store the difficulty
        self.difficulty = difficulty

        # Add destructible asteroid properties
        self.is_asteroid = False
        self.max_health = 1
        self.health = 1
        self.flash_timer = 0.0

        # Add a creation timestamp for age-based management
        self.creation_time = pygame.time.get_ticks()

# Choose a random hazard type with difficulty-based weighting
        if self.difficulty == "Easy":
            # In Easy mode, more floating hazards (easier to avoid)
            weights = [0.7, 0.3]  # meteor, space_mine
        elif self.difficulty == "Hard":
            # In Hard mode, more pulsing hazards (harder to avoid)
            weights = [0.3, 0.7]  # meteor, space_mine
        elif self.difficulty == "Cosmic":
            # In Cosmic mode, even more pulsing hazards
            weights = [0.2, 0.8]  # meteor, space_mine
        elif self.difficulty == "DEV":
            # In DEV mode, more pulsing hazards for challenge despite invincibility
            weights = [0.2, 0.8]  # meteor, space_mine
        else:  # Normal
            # In Normal mode, equal distribution
            weights = [0.5, 0.5]  # meteor, space_mine

        # Choose hazard type based on weights
        hazard_index = random.choices(range(len(self.HAZARD_TYPES)), weights=weights, k=1)[0]
        self.hazard_type = self.HAZARD_TYPES[hazard_index]

        # Set properties based on hazard type
        self.scale = random.uniform(*self.hazard_type['scale_range'])
        self.behavior = self.hazard_type['behavior']

        # Adjust speed based on difficulty
        base_speed_range = self.hazard_type['speed_range']
        if self.difficulty == "Easy":
            # Slower hazards in Easy mode
            speed_range = (base_speed_range[0] * 0.8, base_speed_range[1] * 0.8)
        elif self.difficulty == "Hard":
            # Faster hazards in Hard mode
            speed_range = (base_speed_range[0] * 1.2, base_speed_range[1] * 1.2)
        elif self.difficulty == "Cosmic":
            # Even faster hazards in Cosmic mode
            speed_range = (base_speed_range[0] * 1.5, base_speed_range[1] * 1.5)
        elif self.difficulty == "DEV":
            # Faster hazards in DEV mode for challenge despite invincibility
            speed_range = (base_speed_range[0] * 1.8, base_speed_range[1] * 1.8)
        else:  # Normal
            speed_range = base_speed_range

        # Random velocity for floating in space (both x and y directions)
        speed = random.uniform(*speed_range)
        angle = random.uniform(0, 2 * math.pi)  # Random direction
        self.velocity_x = math.cos(angle) * speed
        self.velocity_y = math.sin(angle) * speed

        # Additional properties for behaviors
        self.rotation = random.uniform(0, 360)  # Random initial rotation
        self.rotation_speed = random.uniform(0.5, 2)  # Slower rotation for space floating
        self.pulse_size = 1.0
        self.pulse_direction = 0.01  # Slower pulsing
        self.pulse_counter = 0

        # Load the image
        self.original_image = load_image(self.hazard_type['image'], scale=self.scale)
        self.image = self.original_image.copy()

        # Set position near the player's current world view when available.
        self.rect = self.image.get_rect()
        # Create a smaller hitbox (70% of the original size)
        self.size = max(self.rect.width, self.rect.height)
        self.hitbox = self.rect.inflate(-int(self.rect.width * 0.3), -int(self.rect.height * 0.3))
        if player:
            spawn_margin = 150
            min_x = player.rect.centerx - SCREEN_WIDTH // 2 - spawn_margin
            max_x = player.rect.centerx + SCREEN_WIDTH // 2 + spawn_margin
            min_y = player.rect.centery - SCREEN_HEIGHT // 2 - spawn_margin
            max_y = player.rect.centery + SCREEN_HEIGHT // 2 + spawn_margin
            side = random.randint(0, 3)
            if side == 0:
                self.rect.x = random.randint(min_x, max_x)
                self.rect.y = min_y - self.rect.height
            elif side == 1:
                self.rect.x = max_x
                self.rect.y = random.randint(min_y, max_y)
            elif side == 2:
                self.rect.x = random.randint(min_x, max_x)
                self.rect.y = max_y
            else:
                self.rect.x = min_x - self.rect.width
                self.rect.y = random.randint(min_y, max_y)
        else:
            self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
            self.rect.y = random.randint(0, SCREEN_HEIGHT - self.rect.height)

        # Store exact position for smooth movement
        self.exact_x = float(self.rect.x)
        self.exact_y = float(self.rect.y)

    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        # Update position based on behavior
        if self.behavior == 'floating':
            # Update position based on velocity (floating in space)
            self.exact_x += self.velocity_x * frame_scale
            self.exact_y += self.velocity_y * frame_scale

            # Rotate the hazard
            self.rotation = (self.rotation + self.rotation_speed * frame_scale) % 360
            self.image = get_rotated_image(self.original_image, self.rotation)

        elif self.behavior == 'pulsing':
            # Update position based on velocity (floating in space)
            self.exact_x += self.velocity_x * frame_scale
            self.exact_y += self.velocity_y * frame_scale

            # Pulse size effect
            self.pulse_size += self.pulse_direction * frame_scale
            if self.pulse_size > 1.2 or self.pulse_size < 0.8:
                self.pulse_direction *= -1

            # Scale the image
            scaled_size = int(self.size * self.pulse_size)
            self.image = get_scaled_image(
                self.original_image, 
                scaled_size, scaled_size
            )

        # Apply flash effect if active
        if getattr(self, 'flash_timer', 0) > time.time():
            # Create a tinted copy of the image
            flash_image = self.image.copy()
            flash_image.fill((255, 100, 100, 255), special_flags=pygame.BLEND_MULT)
            self.image = flash_image

        # Update rect position
        self.rect.x = int(self.exact_x)
        self.rect.y = int(self.exact_y)

        # Keep the center position after rotation/scaling
        old_center = self.rect.center
        self.rect = self.image.get_rect()
        self.rect.center = old_center

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center

        # Check if this hazard should be despawned
        # Use the game reference that was set during creation
        if hasattr(self, 'game') and self.game and hasattr(self.game, 'player') and self.game.player:
            player = self.game.player

            # Calculate distance to player
            dx = self.rect.centerx - player.rect.centerx
            dy = self.rect.centery - player.rect.centery
            distance_squared = dx*dx + dy*dy

            # Define maximum distance based on screen size and level
            # Higher levels allow hazards to exist further away
            base_max_distance = max(SCREEN_WIDTH, SCREEN_HEIGHT) * 2
            level_factor = 1.0 + (self.game.level * 0.1)  # 10% increase per level
            max_distance_squared = (base_max_distance * level_factor) ** 2

            # Check if hazard is too far from player
            if distance_squared > max_distance_squared:
                self.kill()
                return

            # Check if hazard has been alive for too long
            current_time = pygame.time.get_ticks()
            max_lifetime = 90000 + (self.game.level * 5000)  # 90 seconds + 5 seconds per level
            if current_time - self.creation_time > max_lifetime:
                # Only despawn if it's far enough from the player
                # This prevents hazards from suddenly disappearing in front of the player
                min_despawn_distance = SCREEN_WIDTH // 2
                if distance_squared > (min_despawn_distance ** 2):
                    self.kill()
                    return

# GravityWell class
class GravityWell(pygame.sprite.Sprite):
    def __init__(self, x, y, game=None):
        super().__init__()
        self.game = game
        self.radius = 200 # Attraction radius
        self.pull_strength = 2.5 # Base pull force factor
        
        # Create a transparent surface for the procedural vortex
        self.image = pygame.Surface((400, 400), pygame.SRCALPHA)
        self.rect = self.image.get_rect()
        self.rect.center = (x, y)
        self.exact_x = float(self.rect.x)
        self.exact_y = float(self.rect.y)
        
        self.rotation = 0.0
        
    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        self.rotation = (self.rotation + 2.0 * frame_scale) % 360
        
        # Redraw vortex on self.image
        self.image.fill((0, 0, 0, 0))
        center = (200, 200)
        
        # Pulsing outer ring
        pulse_factor = 1.0 + 0.15 * math.sin(time.time() * 5.0)
        
        # Faint outer bounds
        pygame.draw.circle(self.image, (138, 43, 226, 30), center, int(180 * pulse_factor), 1)
        pygame.draw.circle(self.image, (0, 191, 255, 20), center, int(140 * pulse_factor), 1)
        
        # Rotating rings and orbiting nodes
        for r in [40, 70, 100, 130, 160]:
            speed_mult = -1.5 if r % 60 == 0 else 1.0
            ring_angle = math.radians(self.rotation * speed_mult)
            
            # Glowing rings
            color = (138, 43, 226, int(160 - r * 0.8)) if r % 60 == 0 else (0, 191, 255, int(160 - r * 0.8))
            pygame.draw.circle(self.image, color, center, r, 1)
            
            # Nodes
            for j in range(4):
                node_angle = ring_angle + (j * math.pi / 2.0)
                node_x = int(center[0] + r * math.cos(node_angle))
                node_y = int(center[1] + r * math.sin(node_angle))
                node_color = (0, 255, 255, 220) if r % 60 == 0 else (255, 0, 255, 220)
                pygame.draw.circle(self.image, node_color, (node_x, node_y), 3)
                
        # Singularity core
        pygame.draw.circle(self.image, (10, 5, 20, 255), center, 30) # Dark singularity
        pygame.draw.circle(self.image, (255, 0, 255, 255), center, 30, 2) # Core edge
        pygame.draw.circle(self.image, (0, 255, 255, int(140 + 60 * pulse_factor)), center, 15) # Pulse core glow

# PowerUp class
class PowerUp(pygame.sprite.Sprite):
    def __init__(self, player=None):
        super().__init__()
        # Choose a power-up type
        power_up_types = ["shield", "vacuum"]  # Added vacuum, removed speed as it's deprecated
        self.type = random.choice(power_up_types)

        # Add a creation timestamp for age-based management
        self.creation_time = pygame.time.get_ticks()

        # Load the power-up image based on type
        self.scale = 0.08
        if self.type == "shield":
            self.original_image = load_image('powerup_shield.png', scale=self.scale)
        elif self.type == "vacuum":
            self.original_image = load_image('powerup_vacuum.png', scale=self.scale)
        else:
            # Fallback to shield if image loading fails
            self.type = "shield"
            self.original_image = load_image('powerup_shield.png', scale=self.scale)

        self.base_image = self.original_image.copy()
        self.image = self.base_image.copy()

        # Create a rect and a smaller hitbox
        self.rect = self.image.get_rect()
        self.hitbox = self.rect.inflate(-int(self.rect.width * 0.2), -int(self.rect.height * 0.2))

        # Animation variables
        self.animation_frame = 0
        self.animation_speed = 0.1
        self.last_update = pygame.time.get_ticks()
        self.pulse_scale = 1.0
        self.pulse_direction = 0.01

        # Set position near the player's current world view when available.
        self.rect = self.image.get_rect()
        if player:
            spawn_margin = 120
            self.rect.x = random.randint(
                player.rect.centerx - SCREEN_WIDTH // 2 - spawn_margin,
                player.rect.centerx + SCREEN_WIDTH // 2 + spawn_margin,
            )
            self.rect.y = random.randint(
                player.rect.centery - SCREEN_HEIGHT // 2 - spawn_margin,
                player.rect.centery + SCREEN_HEIGHT // 2 + spawn_margin,
            )
        else:
            self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
            self.rect.y = random.randint(0, SCREEN_HEIGHT - self.rect.height)
        self.duration = 5  # Power-up effect duration in seconds

        # Random velocity for floating in space (both x and y directions)
        speed = random.uniform(0.1, 0.5)  # Slower speed for power-ups
        angle = random.uniform(0, 2 * math.pi)  # Random direction
        self.velocity_x = math.cos(angle) * speed
        self.velocity_y = math.sin(angle) * speed

        # Store exact position for smooth movement
        self.exact_x = float(self.rect.x)
        self.exact_y = float(self.rect.y)

        # Add some floating movement for additional effect
        self.float_counter = random.uniform(0, math.pi * 2)
        self.float_speed = random.uniform(0.01, 0.03)  # Slower floating
        self.float_amount = random.uniform(0.2, 0.5)  # Smaller floating amount

    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        # Update animation
        now = pygame.time.get_ticks()
        if now - self.last_update > 50:  # Update animation every 50ms
            self.last_update = now
            self.animation_frame += self.animation_speed * frame_scale

            # Update pulse effect
            self.pulse_scale += self.pulse_direction * frame_scale
            if self.pulse_scale > 1.1 or self.pulse_scale < 0.9:
                self.pulse_direction *= -1

            # Scale the image for pulsing effect
            new_width = int(self.base_image.get_width() * self.pulse_scale)
            new_height = int(self.base_image.get_height() * self.pulse_scale)
            self.image = get_scaled_image(self.base_image, new_width, new_height)

            # Update rect to match new image size
            old_center = self.rect.center
            self.rect = self.image.get_rect()
            self.rect.center = old_center

        # Floating movement (additional subtle movement)
        self.float_counter += self.float_speed * frame_scale
        float_offset = math.sin(self.float_counter) * self.float_amount

        # Update position based on velocity (floating in space)
        self.exact_x += (self.velocity_x + float_offset) * frame_scale
        self.exact_y += self.velocity_y * frame_scale
        self.rect.x = int(self.exact_x)
        self.rect.y = int(self.exact_y)

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center

        # Check if this power-up should be despawned
        # Use the game reference that was set during creation
        if hasattr(self, 'game') and self.game and hasattr(self.game, 'player') and self.game.player:
            player = self.game.player

            # Calculate distance to player
            dx = self.rect.centerx - player.rect.centerx
            dy = self.rect.centery - player.rect.centery
            distance_squared = dx*dx + dy*dy

            # Define maximum distance based on screen size and level
            # Higher levels allow power-ups to exist further away
            base_max_distance = max(SCREEN_WIDTH, SCREEN_HEIGHT) * 2
            level_factor = 1.0 + (self.game.level * 0.1)  # 10% increase per level
            max_distance_squared = (base_max_distance * level_factor) ** 2

            # Check if power-up is too far from player
            if distance_squared > max_distance_squared:
                self.kill()
                return

            # Check if power-up has been alive for too long
            current_time = pygame.time.get_ticks()
            max_lifetime = 30000  # 30 seconds (power-ups should be rarer and not stay around too long)
            if current_time - self.creation_time > max_lifetime:
                # Only despawn if it's far enough from the player
                # This prevents power-ups from suddenly disappearing in front of the player
                min_despawn_distance = SCREEN_WIDTH // 2
                if distance_squared > (min_despawn_distance ** 2):
                    self.kill()
                    return

# Projectile class
class Projectile(pygame.sprite.Sprite):
    def __init__(self, x, y, angle=0, cost=1, damage=1, ammo_type='basic'):
        super().__init__()
        # Store ammo type and damage
        self.ammo_type = ammo_type
        self.damage = damage
        self.explosion_radius = 30 if ammo_type == 'explosive' else 0
        self.penetration = 2 if ammo_type == 'piercing' else 1

        # Set appearance based on ammo type
        if ammo_type == 'basic':
            color = YELLOW
        elif ammo_type == 'explosive':
            color = RED
        elif ammo_type == 'piercing':
            color = BLUE
        else:
            color = YELLOW  # Default fallback

        # Create projectile image
        self.image = pygame.Surface((10, 10), pygame.SRCALPHA)
        pygame.draw.circle(self.image, color, (5, 5), 5)

        # Set position
        self.rect = self.image.get_rect()
        self.rect.centerx = x
        self.rect.centery = y
        self.origin_x = x
        self.origin_y = y
        self.creation_time = pygame.time.get_ticks()
        self.max_lifetime = 2500
        self.max_distance = max(SCREEN_WIDTH, SCREEN_HEIGHT) * 1.5

        # Create a hitbox for collision detection
        self.hitbox = self.rect.inflate(-2, -2)  # Slightly smaller hitbox

        # Calculate velocity based on angle (projectiles move in the direction the player is facing)
        self.speed = 10  # Projectile speed
        angle_rad = math.radians(angle)
        self.velocity_x = -math.sin(angle_rad) * self.speed
        self.velocity_y = -math.cos(angle_rad) * self.speed

        # Store exact position for smooth movement
        self.exact_x = float(self.rect.x)
        self.exact_y = float(self.rect.y)

        # Cost in points to fire this projectile
        self.cost = cost

    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        # Move based on velocity
        self.exact_x += self.velocity_x * frame_scale
        self.exact_y += self.velocity_y * frame_scale
        self.rect.x = int(self.exact_x)
        self.rect.y = int(self.exact_y)

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center

        dx = self.rect.centerx - self.origin_x
        dy = self.rect.centery - self.origin_y
        if dx * dx + dy * dy > self.max_distance * self.max_distance:
            self.kill()
            return

        if pygame.time.get_ticks() - self.creation_time > self.max_lifetime:
            self.kill()
            return

# HubStation class
class HubStation(pygame.sprite.Sprite):
    def __init__(self, x=None, y=None):
        super().__init__()
        # Load the hub station image
        self.original_image = load_image('hub_station.png', scale=0.9)  # Increased to 90% of original size (4.5x larger)
        self.image = self.original_image.copy()

        # Set up rect and hitbox
        self.rect = self.image.get_rect()
        # Create a smaller hitbox (80% of the original size)
        self.hitbox = self.rect.inflate(-int(self.rect.width * 0.2), -int(self.rect.height * 0.2))

        # Set position
        if x is not None and y is not None:
            self.rect.centerx = x
            self.rect.centery = y
        else:
            # Default position (center of the screen)
            self.rect.centerx = SCREEN_WIDTH // 2
            self.rect.centery = SCREEN_HEIGHT // 2

        # The hub station is stationary
        self.velocity_x = 0
        self.velocity_y = 0

        # Slow rotation for visual effect
        self.rotation = 0
        self.rotation_speed = 0.1  # Very slow rotation

    def update(self, dt=None):
        frame_scale = get_frame_scale(dt)
        # Rotate the image slightly for visual effect
        self.rotation = (self.rotation + self.rotation_speed * frame_scale) % 360
        self.image = get_rotated_image(self.original_image, self.rotation)

        # Keep the center position after rotation
        old_center = self.rect.center
        self.rect = self.image.get_rect()
        self.rect.center = old_center

        # Update hitbox position to match rect
        self.hitbox.center = self.rect.center

# Game class
class Game:
    def __init__(self):
        logging.info("Initializing Game class")
        try:
            self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)
            pygame.display.set_caption(TITLE)
            logging.debug(f"Display set to {SCREEN_WIDTH}x{SCREEN_HEIGHT}")

            self.clock = pygame.time.Clock()
            self.state = GameState.MAIN_MENU
            self.navigation_stack = []
            self.previous_state = None  # Compatibility mirror for older screen code.
            self.resume_paused_after_menu = False
            self.level = 1
            self.xp = 0
            self.xp_to_next_level = 100  # XP needed to reach level 2
            self.debris_count = 0
            self.debris_target = 10  # Debris needed to complete level (for mission objectives)
            self.init_contract_system()

            # Developer stats tracking
            self.show_dev_stats = False  # Toggle for developer stats display
            self.fps_values = []  # Store recent FPS values for averaging
            self.last_fps_update = 0  # Time of last FPS update

            # Performance logging variables
            self.start_time = time.time()
            self.last_perf_log_time = 0
            self.last_summary_time = 0
            self.frame_time = 0
            self.performance_logging_enabled = True  # Toggle for performance logging

            # Entity tracking for logging
            self.entity_spawn_count = {"debris": 0, "hazards": 0, "power_ups": 0}
            self.entity_despawn_count = {"debris": 0, "hazards": 0, "power_ups": 0}

            logging.debug(f"Game initialized with level={self.level}, xp={self.xp}, xp_to_next_level={self.xp_to_next_level}")

            # Save profile system
            self.save_profiles = ["Profile 1", "Profile 2", "Profile 3"]
            self.current_save_profile = 0  # Default to first profile
            self.pending_delete_profile = None

            # Ensure save directories exist
            self.ensure_save_directories()

            # Check if the current profile has a live run.
            self.save_profile_active = self.has_active_save()

        except Exception as e:
            logging.critical(f"Error during game initialization: {str(e)}", exc_info=True)
            raise

        # Sound volume control
        self.sound_volume = 0.5  # 50% volume
        self.sound_enabled = True  # Sound effects enabled by default

        # Sound effect timing variables
        self.thrust_sound_time = 0  # Time when thrust sound was last played
        self.thrust_sound_duration = 1000  # Duration of thrust sound in milliseconds
        self.thrust_cooldown_time = 0  # Time when thrust cooldown sound was last played
        self.thrust_cooldown_duration = 500  # Minimum time between cooldown sounds in milliseconds

        # Run statistics tracking
        self.run_stats = {
            'total_runs': 0,
            'highest_level': 0,
            'total_debris_collected': 0,
            'total_credits': 0,
            'total_hazards_destroyed': 0,
            'best_run_credits': 0,
            'best_run_level': 0,
            'current_run_id': 0
        }

        # Initialize pygame_gui
        theme_path = PACKAGE_DIR / 'theme.json'
        if theme_path.exists():
            self.ui_manager = pygame_gui.UIManager((SCREEN_WIDTH, SCREEN_HEIGHT), str(theme_path))
        else:
            self.ui_manager = pygame_gui.UIManager((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.ui_elements = {
            'main_menu': [],
            'options': [],
            'tutorial': [],
            'upgrade_shop': [],
            'profile_select': [],
            'hub_station_menu': [],
            'pause_menu': [],
            'inventory': [],
            'sell_inventory': [],
            'dashboard_nav': []
        }

        # Difficulty settings
        self.difficulty_levels = ["Easy", "Normal", "Hard", "Cosmic", "DEV"]
        self.current_difficulty_index = 1  # Default to Normal
        self.difficulty = self.difficulty_levels[self.current_difficulty_index]

        # Default spawn intervals (will be adjusted by difficulty)
        self.debris_spawn_interval = 1000  # ms
        self.hazard_spawn_interval = 2000  # ms

        # Camera system
        self.camera_offset_x = 0
        self.camera_offset_y = 0

        # Track different types of junk collected
        self.junk_collected = {
            'satellite': 0,
            'fuel_tank': 0,
            'space_junk': 0,
            'iron_refinery': 0,
            'meteorite_iron': 0
        }

        # Fluctuating market multipliers
        self.market_multipliers = {
            'satellite': 1.0,
            'space_junk': 1.0,
            'iron_refinery': 1.0,
            'meteorite_iron': 1.0
        }
        self.market_trends = {
            'satellite': 0,
            'space_junk': 0,
            'iron_refinery': 0,
            'meteorite_iron': 0
        }
        self.gravity_wells = pygame.sprite.Group()

        # Message for hazard destruction
        self.show_hazard_destroyed_message = False
        self.hazard_destroyed_message = ""
        self.hazard_destroyed_message_time = 0
        self.hazard_destroyed_message_duration = 1.5  # seconds to show message

        # Menu buttons
        self.main_menu_buttons = []
        self.options_buttons = []
        self.tutorial_buttons = []

        # Create main menu buttons with dynamic positioning
        button_width = 200
        button_height = 50
        button_x = SCREEN_WIDTH // 2 - button_width // 2

        # Create buttons with temporary positions - they'll be properly positioned in show_main_menu
        self.main_menu_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Start Game", action=GameState.PLAYING)
        )

        self.main_menu_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Options", action=GameState.OPTIONS)
        )


        self.main_menu_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Tutorial", action=GameState.TUTORIAL)
        )

        # Create options menu buttons with temporary positions - they'll be properly positioned in show_options_menu
        # Volume controls
        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Music: 50%", action="toggle_music")
        )

        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Sound FX: ON", action="toggle_sound")
        )

        # Screen resolution options
        self.current_resolution_index = 1  # Default to 1024x768 instead of 800x600
        self.available_resolutions = [(800, 600), (1024, 768), (1280, 720), (1366, 768), (1920, 1080)]

        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  f"Resolution: {self.available_resolutions[self.current_resolution_index][0]}x{self.available_resolutions[self.current_resolution_index][1]}", 
                  action="toggle_resolution")
        )

        # Difficulty options
        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  f"Difficulty: {self.difficulty}", action="toggle_difficulty")
        )

        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height,
                  "Performance Logging: ON", action="toggle_performance_logging")
        )

        # Back button
        self.options_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Back", action=GameState.MAIN_MENU)
        )

        # Create tutorial menu buttons with temporary positions - they'll be properly positioned in show_tutorial
        # Back button
        self.tutorial_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Back", action=GameState.MAIN_MENU)
        )

        # Ship upgrade system
        self.upgrade_buttons = []
        self.upgrade_categories = ["Engines", "Hull", "Vacuum", "Weapons", "Fuel"]
        self.upgrade_levels = {category: 0 for category in self.upgrade_categories}
        self.upgrade_costs = [100, 250, 500, 1000, 2000]  # Cost increases with level
        self.credits = 0  # Currency for upgrades
        self.load_upgrades()  # Load saved upgrades

        # Create back button for upgrade shop with temporary position - it'll be properly positioned in show_upgrade_shop
        self.upgrade_buttons.append(
            Button(button_x, 0, button_width, button_height, 
                  "Back", action=GameState.MAIN_MENU)
        )

        # Skill tree system
        self.skills = {}
        self.skill_tree_ui_elements = []

        # Define skill tree paths and skills

        # Pilot Path - Focus on ship control and maneuverability
        self.skills["pilot_basic"] = Skill(
            id="pilot_basic",
            name="Pilot Basics",
            description="Basic piloting techniques that improve ship handling.",
            xp_cost=40,  # Reduced cost for entry-level skill
            effects={"rotation_speed": 0.7, "max_velocity": 0.4},  # Improved immediate value
            prerequisites=[],
            x_pos=25,
            y_pos=10
        )

        self.skills["advanced_thrusters"] = Skill(
            id="advanced_thrusters",
            name="Advanced Thrusters",
            description="Improved thruster control for better acceleration.",
            xp_cost=100,  # Base cost for tier 1 skill
            effects={"forward_thrust": 0.1, "reverse_thrust": 0.05},
            prerequisites=["pilot_basic"],
            x_pos=25,
            y_pos=25
        )

        self.skills["evasive_maneuvers"] = Skill(
            id="evasive_maneuvers",
            name="Evasive Maneuvers",
            description="Techniques to avoid hazards more effectively.",
            xp_cost=200,  # Exponential increase for tier 2 skill
            effects={"invincible_duration": 0.5},
            prerequisites=["advanced_thrusters"],
            x_pos=15,
            y_pos=40
        )

        self.skills["precision_control"] = Skill(
            id="precision_control",
            name="Precision Control",
            description="Fine-tuned ship control for expert pilots.",
            xp_cost=250,  # Exponential increase for tier 2 skill
            effects={"rotation_speed": 1.0, "max_velocity": 0.5},
            prerequisites=["advanced_thrusters"],
            x_pos=35,
            y_pos=40
        )

        self.skills["master_pilot"] = Skill(
            id="master_pilot",
            name="Master Pilot",
            description="The pinnacle of piloting skill.",
            xp_cost=500,  # Significant investment for master skill
            effects={"forward_thrust": 0.2, "reverse_thrust": 0.1, "rotation_speed": 1.5},
            prerequisites=["evasive_maneuvers", "precision_control"],
            x_pos=25,
            y_pos=55
        )

        # Engineer Path - Focus on ship systems and efficiency
        self.skills["engineer_basic"] = Skill(
            id="engineer_basic",
            name="Engineering Basics",
            description="Basic engineering knowledge for ship maintenance.",
            xp_cost=40,  # Reduced cost for entry-level skill
            effects={"heat_decrease_rate": 1.5, "base_fuel_depletion_rate": -0.12},  # Improved immediate value
            prerequisites=[],
            x_pos=50,
            y_pos=10
        )

        self.skills["fuel_efficiency"] = Skill(
            id="fuel_efficiency",
            name="Fuel Efficiency",
            description="Improved fuel system for better efficiency.",
            xp_cost=100,  # Base cost for tier 1 skill
            effects={"base_fuel_depletion_rate": -0.15, "max_fuel": 10.0},
            prerequisites=["engineer_basic"],
            x_pos=40,
            y_pos=25
        )

        self.skills["heat_management"] = Skill(
            id="heat_management",
            name="Heat Management",
            description="Advanced cooling systems for better heat dissipation.",
            xp_cost=100,  # Base cost for tier 1 skill
            effects={"heat_decrease_rate": 2.0, "heat_increase_rate": -0.5},
            prerequisites=["engineer_basic"],
            x_pos=60,
            y_pos=25
        )

        self.skills["reinforced_hull"] = Skill(
            id="reinforced_hull",
            name="Reinforced Hull",
            description="Strengthened ship hull for better durability.",
            xp_cost=225,  # Exponential increase for tier 2 skill
            effects={"health": 1},
            prerequisites=["fuel_efficiency"],
            x_pos=40,
            y_pos=40
        )

        self.skills["master_engineer"] = Skill(
            id="master_engineer",
            name="Master Engineer",
            description="Expert knowledge of all ship systems.",
            xp_cost=500,  # Significant investment for master skill
            effects={"heat_decrease_rate": 3.0, "base_fuel_depletion_rate": -0.2, "health": 1},
            prerequisites=["heat_management", "reinforced_hull"],
            x_pos=50,
            y_pos=55
        )

        # Collector Path - Focus on debris collection and resource gathering
        self.skills["collector_basic"] = Skill(
            id="collector_basic",
            name="Collector Basics",
            description="Basic techniques for efficient debris collection.",
            xp_cost=40,  # Reduced cost for entry-level skill
            effects={"vacuum_range": 7.0},  # Improved immediate value
            prerequisites=[],
            x_pos=75,
            y_pos=10
        )

        self.skills["expanded_cargo"] = Skill(
            id="expanded_cargo",
            name="Expanded Cargo",
            description="Larger cargo hold for more efficient collection.",
            xp_cost=100,  # Base cost for tier 1 skill
            effects={"credits_multiplier": 0.1},  # 10% more credits
            prerequisites=["collector_basic"],
            x_pos=75,
            y_pos=25
        )

        self.skills["resource_scanner"] = Skill(
            id="resource_scanner",
            name="Resource Scanner",
            description="Advanced scanner for locating valuable debris.",
            xp_cost=200,  # Exponential increase for tier 2 skill
            effects={"valuable_debris_chance": 0.1},  # 10% more chance of valuable debris
            prerequisites=["expanded_cargo"],
            x_pos=65,
            y_pos=40
        )

        self.skills["vacuum_upgrade"] = Skill(
            id="vacuum_upgrade",
            name="Vacuum Upgrade",
            description="Enhanced vacuum system for wider collection range.",
            xp_cost=200,  # Exponential increase for tier 2 skill
            effects={"vacuum_range": 10.0},
            prerequisites=["expanded_cargo"],
            x_pos=85,
            y_pos=40
        )

        self.skills["master_collector"] = Skill(
            id="master_collector",
            name="Master Collector",
            description="Expert at finding and collecting space debris.",
            xp_cost=500,  # Significant investment for master skill
            effects={"vacuum_range": 15.0, "credits_multiplier": 0.2, "valuable_debris_chance": 0.15},
            prerequisites=["resource_scanner", "vacuum_upgrade"],
            x_pos=75,
            y_pos=55
        )

        # Add GameState for skill tree
        self.ui_elements['skill_tree'] = []

        # Load unlocked skills
        self.load_skills()

        # Create sprite groups
        self.all_sprites = pygame.sprite.Group()
        self.debris = pygame.sprite.Group()
        self.hazards = pygame.sprite.Group()
        self.power_ups = pygame.sprite.Group()
        self.projectiles = pygame.sprite.Group()  # New group for player projectiles
        self.hub_stations = pygame.sprite.Group()  # New group for hub stations
        self.gravity_wells = pygame.sprite.Group()

        # Create player
        self.player = Player()
        self.all_sprites.add(self.player)

        # Create hub station
        self.hub_station = None  # Will be created in spawn_hub_station method

        # Timing variables
        self.debris_spawn_timer = 0
        self.hazard_spawn_timer = 0
        self.power_up_spawn_timer = 0
        self.font = get_font(36)

        # Load sound effects
        self.sounds = {}
        self.load_sounds()

        # Background music
        self.music_volume = 0.5  # 50% volume
        self.current_music = None
        self.load_music()

        # Level completion message
        self.show_level_message = False
        self.level_message_time = 0
        self.level_message_duration = 2  # seconds

        # Game over reason
        self.game_over_reason = None

        # Power-up message
        self.show_power_up_message = False
        self.power_up_message = ""
        self.power_up_message_time = 0
        self.power_up_message_duration = 2  # seconds

        # Combo message
        self.show_combo_message = False
        self.combo_message = ""
        self.combo_message_time = 0
        self.combo_message_duration = 1.5  # seconds

        # Load background image
        try:
            self.background_image = load_image('background_stars.png')
            # Scale the background to fit the screen
            self.background_image = pygame.transform.smoothscale(self.background_image, (SCREEN_WIDTH, SCREEN_HEIGHT))
            self.has_background_image = True
        except Exception as e:
            print(f"Could not load background image: {e}")
            self.has_background_image = False

        # Create parallax background layers
        self.bg_layers = []

        # Load distant planet background
        try:
            self.distant_planet = load_image('background_distant_planet.png')
            # Scale the planet to a reasonable size
            planet_width = int(SCREEN_WIDTH * 0.4)  # 40% of screen width
            planet_height = int(planet_width * (self.distant_planet.get_height() / self.distant_planet.get_width()))
            self.distant_planet = pygame.transform.smoothscale(self.distant_planet, (planet_width, planet_height))

            # Position the planet initially just off the right side of the screen
            self.planet_x = SCREEN_WIDTH + planet_width // 4  # Start with part of the planet visible
            self.planet_y = SCREEN_HEIGHT // 4  # Position in the upper part of the screen

            # Set a very slow movement speed for the planet
            self.planet_speed = 0.05  # Extremely slow parallax speed
            self.planet_direction = -1  # Moving left
            self.planet_width = planet_width  # Store the planet width for boundary checking
            self.has_distant_planet = True
        except Exception as e:
            print(f"Could not load distant planet image: {e}")
            self.has_distant_planet = False

        # Distant stars (slowest moving)
        self.bg_layers.append({
            'stars': [],
            'speed': 0.2,  # Slowest speed
            'size_range': (1, 2),
            'count': 50,
            'color_range': (50, 150)  # Dimmer stars
        })

        # Mid-distance stars
        self.bg_layers.append({
            'stars': [],
            'speed': 0.5,  # Medium speed
            'size_range': (1, 3),
            'count': 30,
            'color_range': (100, 200)  # Medium brightness
        })

        # Foreground stars (fastest moving)
        self.bg_layers.append({
            'stars': [],
            'speed': 1.0,  # Fastest speed
            'size_range': (2, 3),
            'count': 20,
            'color_range': (150, 255)  # Brightest stars
        })

        # Initialize stars for each layer
        for layer in self.bg_layers:
            for i in range(layer['count']):
                x = random.randint(0, SCREEN_WIDTH)
                y = random.randint(0, SCREEN_HEIGHT)
                size = random.randint(*layer['size_range'])
                brightness = random.randint(*layer['color_range'])
                layer['stars'].append([x, y, size, brightness])

        # Apply persisted options after the player, UI manager, assets, and
        # resolution-dependent resources are initialized.
        self.load_settings()
        if self.state is None and hasattr(self, '_restore_state'):
            self.state = self._restore_state
            delattr(self, '_restore_state')

    def spawn_debris(self):
        # Get entity logger
        entity_logger = logging.getLogger('cosmic.entity')
        perf_logger = logging.getLogger('cosmic.performance')

        # Start timing spawn operation
        spawn_start_time = time.time()

        # Calculate level-based spawn interval (decreases as level increases)
        level_factor = max(0.5, 1.0 - (self.level - 1) * 0.05)  # 5% faster per level, min 50% of original time
        current_interval = self.debris_spawn_interval * level_factor

        # Use difficulty and level-based spawn interval
        if pygame.time.get_ticks() - self.debris_spawn_timer > current_interval:
            self.debris_spawn_timer = pygame.time.get_ticks()

            # Determine if we should spawn multiple debris based on level
            spawn_count = 1
            if self.level > 5:
                # After level 5, chance to spawn multiple debris increases
                multi_spawn_chance = min(0.5, (self.level - 5) * 0.05)  # 5% per level above 5, max 50%
                if random.random() < multi_spawn_chance:
                    max_debris = min(4, 1 + self.level // 5)
                    # Ensure max_debris is at least 2 to avoid empty range in randrange
                    if max_debris < 2:
                        max_debris = 2
                    spawn_count = random.randint(2, max_debris)  # More debris at higher levels

                    # Log multi-spawn event
                    entity_logger.debug(f"Multi-spawn triggered: {spawn_count} debris objects")

            # Get the current sector theme for spawn weighting.
            area_theme = self.get_area_theme()
            sector = self.get_current_sector()

            # Log spawn attempt
            entity_logger.info(f"Spawning {spawn_count} debris in {area_theme} | Level: {self.level} | Difficulty: {self.difficulty}")

            # Track spawned debris types
            spawned_types = {}

            # Spawn the debris
            for _ in range(spawn_count):
                new_debris = Debris(player=self.player, difficulty=self.difficulty)  # Pass player and difficulty
                new_debris.game = self  # Pass a reference to the game instance

                # Collector skills can bias occasional spawns toward valuable debris.
                valuable_chance = getattr(self, 'valuable_debris_chance', 0)
                if valuable_chance > 0 and random.random() < valuable_chance:
                    new_debris.debris_type = new_debris.DEBRIS_TYPES[3]  # iron_refinery
                    new_debris.scale = random.uniform(*new_debris.debris_type['scale_range'])
                    new_debris.value = new_debris.debris_type['value']

                # Apply sector effects to debris.
                if area_theme == "asteroid_field":
                    # More satellites in asteroid fields
                    if random.random() < 0.6:
                        new_debris.debris_type = new_debris.DEBRIS_TYPES[0]  # satellite
                        new_debris.value = int(new_debris.value * 1.2)  # 20% more valuable
                elif area_theme == "radiation_zone":
                    # More fuel tanks in radiation zones
                    if random.random() < 0.6:
                        new_debris.debris_type = new_debris.DEBRIS_TYPES[1]  # fuel_tank
                        # Fuel tanks are smaller in radiation zones
                        new_debris.scale *= 0.8
                elif area_theme == "debris_cloud":
                    # More space junk and iron refineries in debris clouds
                    if random.random() < 0.7:
                        if random.random() < 0.6:
                            new_debris.debris_type = new_debris.DEBRIS_TYPES[2]  # space_junk
                            # Space junk moves faster in debris clouds
                            new_debris.velocity_x *= 1.3
                            new_debris.velocity_y *= 1.3
                        else:
                            new_debris.debris_type = new_debris.DEBRIS_TYPES[3]  # iron_refinery
                            # Iron refineries are more valuable in debris clouds
                            new_debris.value = int(new_debris.value * 1.2)  # 20% more valuable

                if sector.get('debris_speed_multiplier', 1.0) != 1.0:
                    new_debris.velocity_x *= sector['debris_speed_multiplier']
                    new_debris.velocity_y *= sector['debris_speed_multiplier']
                if sector.get('reward_multiplier', 1.0) != 1.0:
                    new_debris.value = max(1, int(new_debris.value * sector['reward_multiplier']))

                # Reload image with potentially new properties
                new_debris.original_image = load_image(new_debris.debris_type['image'], scale=new_debris.scale)
                new_debris.image = new_debris.original_image.copy()

                # Track debris type for logging
                debris_type = new_debris.debris_type['name']
                if debris_type in spawned_types:
                    spawned_types[debris_type] += 1
                else:
                    spawned_types[debris_type] = 1

                # Limit the number of debris objects to prevent performance issues
                # If we have too many debris objects, remove the oldest ones
                max_debris_count = 100 + (self.level * 5)  # Base amount plus level-based increase
                if len(self.debris) > max_debris_count:
                    # Get the oldest debris (first in the group)
                    oldest_debris = next(iter(self.debris), None)
                    if oldest_debris:
                        oldest_debris.kill()
                        # Log removal of oldest debris
                        entity_logger.debug(f"Removed oldest debris ({oldest_debris.debris_type['name']}) due to count limit")
                        # Update entity despawn count
                        self.entity_despawn_count["debris"] += 1

                self.all_sprites.add(new_debris)
                self.debris.add(new_debris)

                # Update entity spawn count
                self.entity_spawn_count["debris"] += 1

                # Log detailed entity information
                entity_logger.debug(f"Spawned {debris_type} at ({new_debris.rect.x}, {new_debris.rect.y}) | " +
                                   f"Velocity: ({new_debris.velocity_x:.1f}, {new_debris.velocity_y:.1f}) | " +
                                   f"Value: {new_debris.value} | Scale: {new_debris.scale:.1f}")

            # Log spawn summary
            entity_logger.info(f"Spawned debris summary: {', '.join([f'{k}: {v}' for k, v in spawned_types.items()])}")

            # Log spawn time if it took longer than expected
            spawn_time = (time.time() - spawn_start_time) * 1000  # ms
            if spawn_time > 10:  # Only log if it took more than 10ms
                perf_logger.debug(f"Debris spawn operation took {spawn_time:.2f} ms")

    def spawn_hazard(self):
        # Get entity logger
        entity_logger = logging.getLogger('cosmic.entity')
        perf_logger = logging.getLogger('cosmic.performance')

        # Start timing spawn operation
        spawn_start_time = time.time()

        # Calculate level-based spawn interval (decreases as level increases)
        level_factor = max(0.5, 1.0 - (self.level - 1) * 0.05)  # 5% faster per level, min 50% of original time
        sector = self.get_current_sector()
        current_interval = self.hazard_spawn_interval * level_factor * sector.get('hazard_interval_multiplier', 1.0)

        # Use difficulty and level-based spawn interval
        if pygame.time.get_ticks() - self.hazard_spawn_timer > current_interval:
            self.hazard_spawn_timer = pygame.time.get_ticks()

            # Check for rare ambient gravity well in mine_belt sector
            if sector['id'] == 'mine_belt' and len(self.gravity_wells) < 1 and random.random() < 0.05:
                angle = random.uniform(0, 2 * math.pi)
                distance = random.uniform(400, 600)
                well_x = self.player.rect.centerx + math.cos(angle) * distance
                well_y = self.player.rect.centery + math.sin(angle) * distance
                well = GravityWell(well_x, well_y, game=self)
                self.gravity_wells.add(well)
                self.all_sprites.add(well)

            # Determine if we should spawn multiple hazards based on level
            spawn_count = 1
            if self.level > 3:
                # After level 3, chance to spawn multiple hazards increases
                multi_spawn_chance = min(0.4, (self.level - 3) * 0.04)  # 4% per level above 3, max 40%
                if random.random() < multi_spawn_chance:
                    max_hazards = min(3, 1 + self.level // 7)
                    # Ensure max_hazards is at least 2 to avoid empty range in randrange
                    if max_hazards < 2:
                        max_hazards = 2
                    spawn_count = random.randint(2, max_hazards)  # More hazards at higher levels

                    # Log multi-spawn event
                    entity_logger.debug(f"Multi-spawn triggered: {spawn_count} hazards")

            # Get the current area theme based on level
            area_theme = self.get_area_theme()

            # Log spawn attempt
            entity_logger.info(f"Spawning {spawn_count} hazards in {area_theme} | Level: {self.level} | Difficulty: {self.difficulty}")

            # Track spawned hazard types
            spawned_types = {}

            # Spawn the hazards
            for _ in range(spawn_count):
                new_hazard = Hazard(difficulty=self.difficulty, player=self.player)  # Pass difficulty and player
                new_hazard.game = self  # Pass a reference to the game instance

                # Determine if this should be a Destructible Asteroid!
                is_asteroid_sector = sector['id'] in ('mine_belt', 'refinery_wake')
                asteroid_chance = 0.35 if is_asteroid_sector else (0.1 if self.level > 2 else 0)

                if random.random() < asteroid_chance:
                    new_hazard.is_asteroid = True
                    new_hazard.hazard_type = new_hazard.HAZARD_TYPES[0]  # meteor visual base
                    new_hazard.behavior = 'floating'
                    new_hazard.scale = random.uniform(0.08, 0.12) * 1.8
                    new_hazard.max_health = 3 + (self.level // 4)
                    new_hazard.health = new_hazard.max_health
                    
                    # Slow them down
                    new_hazard.velocity_x *= 0.4
                    new_hazard.velocity_y *= 0.4
                else:
                    # Apply area theme effects to hazard
                    if area_theme == "asteroid_field":
                        # More meteors in asteroid fields
                        if random.random() < 0.8:
                            new_hazard.hazard_type = new_hazard.HAZARD_TYPES[0]  # meteor
                            new_hazard.behavior = 'floating'
                            # Meteors are larger in asteroid fields
                            new_hazard.scale *= 1.3
                    elif area_theme == "radiation_zone":
                        # More space mines in radiation zones
                        if random.random() < 0.7:
                            new_hazard.hazard_type = new_hazard.HAZARD_TYPES[1]  # space_mine
                            new_hazard.behavior = 'pulsing'
                            # Mines pulse faster in radiation zones
                            new_hazard.pulse_direction *= 1.5
                    elif area_theme == "debris_cloud":
                        # Mix of hazards in debris clouds
                        # Hazards move faster in debris clouds
                        new_hazard.velocity_x *= 1.2
                        new_hazard.velocity_y *= 1.2

                # Reload image with potentially new properties
                new_hazard.original_image = load_image(new_hazard.hazard_type['image'], scale=new_hazard.scale)
                new_hazard.image = new_hazard.original_image.copy()

                # Re-calculate rect and hitbox to match scaled asteroid sizes
                new_hazard.rect = new_hazard.image.get_rect()
                new_hazard.rect.x = int(new_hazard.exact_x)
                new_hazard.rect.y = int(new_hazard.exact_y)
                new_hazard.size = max(new_hazard.rect.width, new_hazard.rect.height)
                new_hazard.hitbox = new_hazard.rect.inflate(-int(new_hazard.rect.width * 0.3), -int(new_hazard.rect.height * 0.3))
                new_hazard.original_image = load_image(new_hazard.hazard_type['image'], scale=new_hazard.scale)
                new_hazard.image = new_hazard.original_image.copy()

                # Track hazard type for logging
                hazard_type = new_hazard.hazard_type['name']
                if hazard_type in spawned_types:
                    spawned_types[hazard_type] += 1
                else:
                    spawned_types[hazard_type] = 1

                self.all_sprites.add(new_hazard)
                self.hazards.add(new_hazard)

                # Update entity spawn count
                self.entity_spawn_count["hazards"] += 1

                # Log detailed entity information
                entity_logger.debug(f"Spawned {hazard_type} at ({new_hazard.rect.x}, {new_hazard.rect.y}) | " +
                                   f"Behavior: {new_hazard.behavior} | Velocity: ({new_hazard.velocity_x:.1f}, {new_hazard.velocity_y:.1f}) | " +
                                   f"Scale: {new_hazard.scale:.1f}")

            # Log spawn summary
            if spawned_types:
                entity_logger.info(f"Spawned hazards summary: {', '.join([f'{k}: {v}' for k, v in spawned_types.items()])}")

            # Log spawn time if it took longer than expected
            spawn_time = (time.time() - spawn_start_time) * 1000  # ms
            if spawn_time > 10:  # Only log if it took more than 10ms
                perf_logger.debug(f"Hazard spawn operation took {spawn_time:.2f} ms")

    def get_area_theme(self):
        """Return the active sector theme used by spawn logic."""
        return self.get_current_sector().get('theme', 'normal')

    def init_contract_system(self):
        """Initialize sector and contract state for run-depth objectives."""
        self.sectors = [
            {
                'id': 'open_orbit',
                'name': 'Open Orbit',
                'theme': 'normal',
                'summary': 'Balanced cleanup route',
                'reward_multiplier': 1.0,
                'hazard_interval_multiplier': 1.0,
                'debris_speed_multiplier': 1.0,
            },
            {
                'id': 'debris_cloud',
                'name': 'Debris Cloud',
                'theme': 'debris_cloud',
                'summary': 'Fast debris, better payouts',
                'reward_multiplier': 1.12,
                'hazard_interval_multiplier': 1.05,
                'debris_speed_multiplier': 1.15,
            },
            {
                'id': 'mine_belt',
                'name': 'Mine Belt',
                'theme': 'radiation_zone',
                'summary': 'More hazards, richer contracts',
                'reward_multiplier': 1.18,
                'hazard_interval_multiplier': 0.72,
                'debris_speed_multiplier': 1.0,
            },
            {
                'id': 'refinery_wake',
                'name': 'Refinery Wake',
                'theme': 'asteroid_field',
                'summary': 'Heavy salvage lane',
                'reward_multiplier': 1.25,
                'hazard_interval_multiplier': 0.9,
                'debris_speed_multiplier': 0.9,
            },
        ]
        self.current_sector_id = 'open_orbit'
        self.active_contract = None
        self.available_contracts = []
        self.contract_streak = 0
        self.active_sector_event = None
        self.next_sector_event_time = time.time() + 25
        self.assign_next_contract()

    def get_current_sector(self):
        for sector in getattr(self, 'sectors', []):
            if sector['id'] == getattr(self, 'current_sector_id', 'open_orbit'):
                return sector
        return self.sectors[0]

    def select_sector_for_level(self):
        if self.level <= 2:
            return 'open_orbit'
        sector_ids = [sector['id'] for sector in self.sectors]
        return sector_ids[((self.level - 1) // 2) % len(sector_ids)]

    def build_contract_templates(self, sector=None):
        """Build contract choices matched to the current level and sector."""
        if not hasattr(self, 'sectors'):
            return []
        sector = sector or self.get_current_sector()
        difficulty_bonus = max(0, self.level - 1)
        return [
            {
                'type': 'collect_any',
                'title': 'Cleanup Sweep',
                'description': 'Collect loose debris',
                'target': 10 + difficulty_bonus * 2,
                'xp': 45 + difficulty_bonus * 8,
                'credits': 25 + difficulty_bonus * 5,
            },
            {
                'type': 'destroy_hazards',
                'title': 'Hazard Control',
                'description': 'Destroy dangerous objects',
                'target': 3 + difficulty_bonus // 2,
                'xp': 65 + difficulty_bonus * 10,
                'credits': 40 + difficulty_bonus * 7,
            },
            {
                'type': 'collect_type',
                'title': 'Salvage Order',
                'description': 'Recover requested salvage',
                'target': 4 + difficulty_bonus,
                'item_type': 'iron_refinery' if sector['id'] == 'refinery_wake' else 'space_junk',
                'xp': 55 + difficulty_bonus * 9,
                'credits': 35 + difficulty_bonus * 6,
            },
        ]

    def assign_contract(self, template, sector=None):
        sector = sector or self.get_current_sector()
        self.active_contract = dict(template)
        self.active_contract.update({
            'progress': 0,
            'sector_id': sector['id'],
            'sector_name': sector['name'],
        })
        self.debris_count = 0
        self.debris_target = self.active_contract['target']
        self.available_contracts = []

    def assign_next_contract(self):
        """Create one active contract matched to the current level and sector."""
        if not hasattr(self, 'sectors'):
            return
        self.current_sector_id = self.select_sector_for_level()
        self.fluctuate_market()
        sector = self.get_current_sector()
        templates = self.build_contract_templates(sector)
        if sector['id'] == 'mine_belt':
            template = templates[1]
        elif sector['id'] in ('debris_cloud', 'refinery_wake'):
            template = templates[2]
        else:
            template = templates[0]
        self.assign_contract(template, sector)

    def refresh_contract_board(self):
        """Prepare station contract choices for the current sector."""
        self.current_sector_id = self.select_sector_for_level()
        self.fluctuate_market()
        sector = self.get_current_sector()
        self.available_contracts = self.build_contract_templates(sector)

    def choose_contract(self, index):
        if not getattr(self, 'available_contracts', None):
            self.refresh_contract_board()
        if 0 <= index < len(self.available_contracts):
            self.assign_contract(self.available_contracts[index], self.get_current_sector())
            self.show_power_up_message = True
            self.power_up_message = f"Accepted: {self.active_contract['title']} in {self.get_current_sector()['name']}"
            self.power_up_message_time = time.time()

    def update_sector_events(self, dt):
        """Trigger and update short sector events during active cleanup."""
        now = time.time()
        event = getattr(self, 'active_sector_event', None)
        if event and now >= event['end_time']:
            if event['type'] == 'gravity_surge':
                for well in list(self.gravity_wells):
                    self.play_sound('damage')
                    well.kill()
            self.active_sector_event = None
            self.next_sector_event_time = now + random.randint(24, 38)
            return

        if not event and now >= getattr(self, 'next_sector_event_time', now + 30):
            sector = self.get_current_sector()
            event_type = random.choice(['solar_flare', 'magnetic_surge', 'supply_drift', 'gravity_surge'])
            if sector['id'] == 'mine_belt':
                event_type = random.choice(['solar_flare', 'magnetic_surge', 'gravity_surge'])
            elif sector['id'] == 'debris_cloud':
                event_type = random.choice(['magnetic_surge', 'supply_drift', 'gravity_surge'])

            names = {
                'solar_flare': 'Solar Flare',
                'magnetic_surge': 'Magnetic Surge',
                'supply_drift': 'Supply Drift',
                'gravity_surge': 'Gravity Surge',
            }
            duration = 18 if event_type == 'gravity_surge' else 8
            self.active_sector_event = {
                'type': event_type,
                'name': names[event_type],
                'end_time': now + duration,
            }
            self.show_power_up_message = True
            self.power_up_message = f"{names[event_type]} detected"
            self.power_up_message_time = now
            if event_type == 'supply_drift':
                self.spawn_power_up(force=True)
            elif event_type == 'gravity_surge':
                angle = random.uniform(0, 2 * math.pi)
                distance = random.uniform(300, 500)
                well_x = self.player.rect.centerx + math.cos(angle) * distance
                well_y = self.player.rect.centery + math.sin(angle) * distance
                well = GravityWell(well_x, well_y, game=self)
                self.gravity_wells.add(well)
                self.all_sprites.add(well)
            return

        event = getattr(self, 'active_sector_event', None)
        if not event:
            return
        if event['type'] == 'solar_flare':
            self.player.engine_heat = min(self.player.max_engine_heat, self.player.engine_heat + 10 * dt)
        elif event['type'] == 'magnetic_surge':
            for debris in self.debris:
                dx = self.player.rect.centerx - debris.rect.centerx
                dy = self.player.rect.centery - debris.rect.centery
                distance = max(1, math.sqrt(dx * dx + dy * dy))
                debris.velocity_x += (dx / distance) * 0.018
                debris.velocity_y += (dy / distance) * 0.018

    def update_contract_progress(self, event_type, amount=1, item_type=None):
        contract = getattr(self, 'active_contract', None)
        if not contract:
            return

        if contract['type'] == 'collect_any' and event_type == 'collect_debris':
            contract['progress'] += amount
        elif contract['type'] == 'collect_type' and event_type == 'collect_debris' and item_type == contract.get('item_type'):
            contract['progress'] += amount
        elif contract['type'] == 'destroy_hazards' and event_type == 'destroy_hazard':
            contract['progress'] += amount

        contract['progress'] = min(contract['progress'], contract['target'])

    def complete_contract_if_ready(self):
        contract = getattr(self, 'active_contract', None)
        if not contract or contract['progress'] < contract['target']:
            return

        self.contract_streak += 1
        streak_bonus = min(50, self.contract_streak * 5)
        sector = self.get_current_sector()
        xp_bonus = int((contract['xp'] + streak_bonus) * sector.get('reward_multiplier', 1.0))
        credit_bonus = int((contract['credits'] + streak_bonus) * sector.get('reward_multiplier', 1.0))
        self.xp += xp_bonus
        self.credits += credit_bonus
        self.play_sound('level_complete')
        logging.info(
            f"Contract completed: {contract['title']} | Sector: {sector['name']} | "
            f"Rewards: {xp_bonus} XP, {credit_bonus} credits | Streak: {self.contract_streak}"
        )
        self.show_power_up_message = True
        self.power_up_message = f"{contract['title']} complete! +{xp_bonus} XP +{credit_bonus} cr"
        self.power_up_message_time = time.time()
        self.assign_next_contract()

    def spawn_power_up(self, force=False):
        # Spawn power-ups less frequently (every 10 seconds)
        if force or pygame.time.get_ticks() - self.power_up_spawn_timer > 10000:
            # Add some randomness to spawn timing
            if force or random.random() < 0.3:  # 30% chance to spawn when timer is up
                self.power_up_spawn_timer = pygame.time.get_ticks()
                new_power_up = PowerUp(player=self.player)
                new_power_up.game = self  # Pass a reference to the game instance
                self.all_sprites.add(new_power_up)
                self.power_ups.add(new_power_up)

    def spawn_hub_station(self):
        logging.info("Attempting to spawn hub station")
        try:
            # Only spawn if we don't already have a hub station
            if not self.hub_station:
                logging.debug("No existing hub station found, creating a new one")

                # Check if player exists and has valid position
                if not hasattr(self, 'player') or not hasattr(self.player, 'rect'):
                    logging.error("Cannot spawn hub station: player or player.rect not found")
                    return

                logging.debug(f"Player position: ({self.player.rect.centerx}, {self.player.rect.centery})")

                # Create a hub station at a fixed position
                # Position it at a distance from the player
                offset_x = random.randint(-2000, 2000)
                offset_y = random.randint(-2000, 2000)
                logging.debug(f"Initial offset: ({offset_x}, {offset_y})")

                # Ensure minimum distance from player
                attempts = 0
                max_attempts = 10  # Prevent infinite loop
                while abs(offset_x) < 1000 and abs(offset_y) < 1000 and attempts < max_attempts:
                    offset_x = random.randint(-2000, 2000)
                    offset_y = random.randint(-2000, 2000)
                    attempts += 1
                    logging.debug(f"Adjusted offset attempt {attempts}: ({offset_x}, {offset_y})")

                x = self.player.rect.centerx + offset_x
                y = self.player.rect.centery + offset_y
                logging.info(f"Spawning hub station at position: ({x}, {y})")

                self.hub_station = HubStation(x, y)
                self.all_sprites.add(self.hub_station)
                self.hub_stations.add(self.hub_station)
                logging.info("Hub station successfully spawned and added to sprite groups")
            else:
                logging.debug("Hub station already exists, skipping spawn")
        except Exception as e:
            logging.error(f"Error spawning hub station: {str(e)}", exc_info=True)

    def check_hitbox_collision(self, sprite1, sprite_group):
        """Custom collision detection using hitboxes instead of rects"""
        hits = []
        for sprite2 in sprite_group:
            if sprite1.hitbox.colliderect(sprite2.rect):  # Use hitbox for player, rect for debris
                hits.append(sprite2)
        return hits

    def check_hazard_collision(self, sprite1, sprite_group):
        """Custom collision detection using hitboxes for both sprites"""
        if hasattr(sprite1, 'invincible') and sprite1.invincible:  # Skip collision check if player is invincible
            return []

        hits = []
        for sprite2 in sprite_group:
            if sprite1.hitbox.colliderect(sprite2.hitbox):  # Use hitboxes for both
                hits.append(sprite2)
        return hits

    def check_projectile_hazard_collisions(self):
        """Check for collisions between projectiles and hazards"""
        hits_dict = {}

        # Check each projectile against all hazards
        for projectile in self.projectiles:
            # Get list of hazards hit by this projectile
            hazard_hits = self.check_hazard_collision(projectile, self.hazards)

            if hazard_hits:
                # Store the projectile and its hits
                hits_dict[projectile] = hazard_hits

        if hits_dict:
            self.play_sound('damage')

            for projectile, hazard_hits in hits_dict.items():
                hazards_to_damage = list(hazard_hits)
                ammo_type = getattr(projectile, 'ammo_type', 'basic')
                if ammo_type == 'explosive':
                    explosion_radius = getattr(projectile, 'explosion_radius', 30)
                    center = projectile.rect.center
                    for hazard in self.hazards:
                        if hazard in hazards_to_damage:
                            continue
                        dx = hazard.rect.centerx - center[0]
                        dy = hazard.rect.centery - center[1]
                        if dx * dx + dy * dy <= explosion_radius * explosion_radius:
                            hazards_to_damage.append(hazard)

                remaining_penetration = len(hazards_to_damage) if ammo_type == 'explosive' else getattr(projectile, 'penetration', 1)
                for hazard in hazards_to_damage:
                    if remaining_penetration <= 0:
                        break
                    if self.damage_hazard(hazard, getattr(projectile, 'damage', 1)):
                        remaining_penetration -= 1
                    elif ammo_type != 'piercing':
                        remaining_penetration = 0

                projectile.penetration = remaining_penetration
                if remaining_penetration <= 0 or ammo_type != 'piercing':
                    projectile.kill()

        return bool(hits_dict)  # Return True if any collisions occurred

    def damage_hazard(self, hazard, damage=1, *, award_rewards=True):
        """Apply damage to a hazard and run the shared destruction rewards."""
        if not hazard.alive() and hazard not in self.hazards:
            return False

        if getattr(hazard, 'is_asteroid', False):
            hazard.health -= damage
            hazard.flash_timer = time.time() + 0.15
            if hazard.health > 0:
                self.play_sound('damage')
                return False

        self.destroy_hazard(hazard, award_rewards=award_rewards)
        return True

    def destroy_hazard(self, hazard, *, award_rewards=True):
        """Remove a hazard and apply XP, contract progress, and asteroid drops."""
        is_asteroid = getattr(hazard, 'is_asteroid', False)
        hazard_center = hazard.rect.center
        hazard.kill()
        self.entity_despawn_count["hazards"] += 1

        if not award_rewards:
            return

        if is_asteroid:
            xp_awarded = 25
            message = f"Asteroid Shattered! +{xp_awarded} XP!"
            num_chunks = random.randint(2, 3)
            for _ in range(num_chunks):
                chunk = Debris(player=self.player, difficulty=self.difficulty)
                chunk.game = self
                chunk.debris_type = chunk.DEBRIS_TYPES[4]
                chunk.scale = random.uniform(*chunk.debris_type['scale_range']) * 1.5
                chunk.value = chunk.debris_type['value']
                offset_x = random.uniform(-15, 15)
                offset_y = random.uniform(-15, 15)
                chunk.rect.centerx = hazard_center[0] + offset_x
                chunk.rect.centery = hazard_center[1] + offset_y
                chunk.exact_x = float(chunk.rect.x)
                chunk.exact_y = float(chunk.rect.y)
                angle = random.uniform(0, 2 * math.pi)
                speed = random.uniform(0.5, 1.2)
                chunk.velocity_x = math.cos(angle) * speed
                chunk.velocity_y = math.sin(angle) * speed
                chunk.original_image = load_image(chunk.debris_type['image'], scale=chunk.scale)
                chunk.image = chunk.original_image.copy()
                self.all_sprites.add(chunk)
                self.debris.add(chunk)
                self.entity_spawn_count["debris"] += 1
        else:
            xp_awarded = 10
            message = f"Hazard destroyed! +{xp_awarded} XP!"

        self.xp += xp_awarded
        self.show_hazard_destroyed_message = True
        self.hazard_destroyed_message = message
        self.hazard_destroyed_message_time = time.time()
        self.update_contract_progress('destroy_hazard')

    def check_collisions(self):
        # Get collision logger
        collision_logger = logging.getLogger('cosmic.collision')
        entity_logger = logging.getLogger('cosmic.entity')
        player_logger = logging.getLogger('cosmic.player')

        # Start timing collision detection
        collision_start_time = time.time()

        # Check for debris collection
        hits = []

        # Normal collection by direct collision
        direct_hits = self.check_hitbox_collision(self.player, self.debris)
        hits.extend(direct_hits)

        # Log direct hits
        if direct_hits:
            collision_logger.debug(f"Direct debris collection: {len(direct_hits)} items")
            for hit in direct_hits:
                entity_logger.debug(f"Collected debris: {hit.debris_type['name']} at position ({hit.rect.x}, {hit.rect.y})")

        # Vacuum power-up: collect nearby debris
        vacuum_hits = []
        if self.player.vacuum_active:
            # Create a larger rect around the player for vacuum effect
            vacuum_rect = self.player.rect.inflate(
                self.player.vacuum_range * 2, 
                self.player.vacuum_range * 2
            )

            # Check for debris in vacuum range
            for debris in self.debris:
                if vacuum_rect.colliderect(debris.rect) and debris not in hits:
                    # Calculate direction vector from debris to player
                    dx = self.player.rect.centerx - debris.rect.centerx
                    dy = self.player.rect.centery - debris.rect.centery
                    # Normalize the vector
                    distance = max(1, math.sqrt(dx*dx + dy*dy))  # Avoid division by zero
                    dx /= distance
                    dy /= distance

                    # Move debris towards player (vacuum effect)
                    debris.exact_x += dx * 5  # Adjust speed as needed
                    debris.exact_y += dy * 5
                    debris.rect.x = int(debris.exact_x)
                    debris.rect.y = int(debris.exact_y)

                    # If debris is very close to player, collect it
                    if distance < 30:  # Adjust threshold as needed
                        hits.append(debris)
                        vacuum_hits.append(debris)
                        debris.kill()

            # Log vacuum hits
            if vacuum_hits:
                collision_logger.debug(f"Vacuum debris collection: {len(vacuum_hits)} items")
                entity_logger.debug(f"Vacuum collected {len(vacuum_hits)} debris items")

        # Remove collected debris
        for hit in direct_hits:
            hit.kill()  # Remove the debris that were directly hit
            # Update entity despawn count
            self.entity_despawn_count["debris"] += 1

        if hits:
            self.play_sound('collect')

            # Log collection summary
            collision_logger.info(f"Debris collected: {len(hits)} | Direct: {len(direct_hits)} | Vacuum: {len(vacuum_hits)}")

            # Track collection time
            collection_time = (time.time() - collision_start_time) * 1000  # ms
            if collection_time > 5:  # Only log if it took more than 5ms
                collision_logger.debug(f"Debris collection processing time: {collection_time:.2f} ms")

            # Update combo
            current_time = time.time()
            self.player.combo_count += len(hits)
            self.player.last_debris_time = current_time

            # Calculate bonus value based on combo
            base_value = 0
            combo_bonus = 0

            for hit in hits:
                base_value += hit.value
                # Add combo bonus (increases with combo count)
                if self.player.combo_count > 1:
                    combo_bonus += hit.value * (self.player.combo_count // 2)

                # Track the type of junk collected
                debris_name = hit.debris_type['name']
                self.junk_collected[debris_name] += 1
                self.update_contract_progress('collect_debris', item_type=debris_name)

                # Handle items based on type
                if debris_name != 'fuel_tank':
                    # Add debris types other than fuel tanks to inventory
                    self.player.inventory.add_item(debris_name, 1)
                # Fuel tanks are consumed directly and not added to inventory

                # Refill fuel if collecting a fuel tank
                if debris_name == 'fuel_tank':
                    fuel_amount = 25.0  # Refill by 25% of max fuel
                    self.player.refill_fuel(fuel_amount)
                    # Show a message about fuel refill
                    self.show_power_up_message = True
                    self.power_up_message = f"Fuel +{int(fuel_amount)}%!"
                    self.power_up_message_time = current_time

            # Award XP based on debris value and combo
            base_xp = base_value * 1.5  # Base XP from debris value
            combo_xp = combo_bonus * 1.5  # Bonus XP from combo

            if self.player.combo_count > 1:
                combo_xp += self.player.combo_count * 3  # Additional bonus XP for combos

            xp_earned = base_xp + combo_xp
            self.xp += int(xp_earned)  # Convert to integer to avoid fractional XP
            credits_earned = int((base_value + combo_bonus) * getattr(self, 'credits_multiplier', 1.0))
            self.credits += credits_earned
            self.debris_count = self.active_contract['progress'] if self.active_contract else self.debris_count + len(hits)

            # Show combo message if combo is active
            if self.player.combo_count > 1:
                self.show_combo_message = True
                self.combo_message = f"Combo x{self.player.combo_count}! +{int(xp_earned)} XP!"
                self.combo_message_time = current_time
            else:
                # Show XP gained message
                self.show_combo_message = True
                self.combo_message = f"+{int(xp_earned)} XP!"
                self.combo_message_time = current_time

        # Check if player is out of fuel
        if self.player.fuel <= 0:
            self.play_sound('game_over')
            self.game_over_reason = "out_of_fuel"
            self.clear_navigation()
            self.replace_state(GameState.GAME_OVER, "Player out of fuel")

        # Check for hazard collisions
        hits = self.check_hazard_collision(self.player, self.hazards)
        for hit in hits:
            hit.kill()  # Remove the hazard

        if hits:
            self.play_sound('damage')
            if self.player.take_damage():
                if self.player.health <= 0:
                    self.play_sound('game_over')
                    self.game_over_reason = "out_of_health"
                    self.clear_navigation()
                    self.replace_state(GameState.GAME_OVER, "Player out of health")

        # Check for power-up collisions
        hits = self.check_hitbox_collision(self.player, self.power_ups)
        for hit in hits:
            hit.kill()  # Remove the power-up

        if hits:
            self.play_sound('power_up')
            for hit in hits:
                self.player.activate_power_up(hit.type, hit.duration)
                # Set power-up message
                power_up_messages = {
                    "shield": "Shield activated!",
                    "vacuum": "Vacuum range extended!"
                }
                self.show_power_up_message = True
                self.power_up_message = power_up_messages[hit.type]
                self.power_up_message_time = time.time()

        # Check for hub station interaction
        # Note: The visual prompt is now handled in show_hub_station_prompt_if_in_range
        # This method only handles the collision detection logic
        try:
            if self.hub_station:
                # Removed per-frame hub station interaction check logging

                # Check if hub station has valid position
                if not hasattr(self.hub_station, 'rect') or not hasattr(self.player, 'rect'):
                    logging.error("Hub station or player rect not found")
                    return

                # Calculate distance between player and hub station
                dx = self.player.rect.centerx - self.hub_station.rect.centerx
                dy = self.player.rect.centery - self.hub_station.rect.centery
                distance = math.sqrt(dx*dx + dy*dy)
                # Removed per-frame distance logging

                # The rest of the interaction logic is now handled in show_hub_station_prompt_if_in_range
            else:
                # Only log when hub station status changes, not every frame
                if getattr(self, '_last_hub_station_status', True):
                    self._last_hub_station_status = False
                    logging.debug("No hub station exists")
        except Exception as e:
            logging.error(f"Error checking hub station interaction: {str(e)}", exc_info=True)

    def load_sounds(self):
        sounds_dir = SOUND_DIR
        if not sounds_dir.exists():
            sounds_dir.mkdir(parents=True, exist_ok=True)
            print(f"Created sound effects directory: {sounds_dir}")

        # Define sound files to load
        sound_files = {
            'collect': 'collect.wav',
            'damage': 'damage.wav',
            'level_complete': 'level_complete.wav',
            'power_up': 'power_up.wav',
            'game_over': 'game_over.wav',
            'junk_cannon': 'junk_cannon.wav',
            'thrust': 'thrust.wav',
            'thrust_cooldown': 'thrust_cooldown.wav'
        }

        if not AUDIO_AVAILABLE:
            self.sounds = {sound_name: None for sound_name in sound_files}
            logging.warning("Sound effects disabled because the audio mixer is unavailable")
            return

        # Load each sound file if it exists, otherwise create a placeholder
        for sound_name, file_name in sound_files.items():
            file_path = sounds_dir / file_name
            if file_path.exists():
                try:
                    self.sounds[sound_name] = pygame.mixer.Sound(str(file_path))
                    print(f"Loaded sound: {file_path}")
                except Exception as e:
                    print(f"Could not load sound file: {file_path}, Error: {e}")
                    self.create_placeholder_sound(sound_name)
            else:
                print(f"Sound file not found: {file_path}, creating placeholder")
                self.create_placeholder_sound(sound_name)

    def create_placeholder_sound(self, sound_name):
        """Create a placeholder sound effect for missing sound files"""
        try:
            # Create a short silent sound as a placeholder
            buffer = pygame.mixer.Sound(buffer=bytes([0] * 44100))  # 1 second of silence
            self.sounds[sound_name] = buffer
        except:
            print(f"Could not create placeholder sound for: {sound_name}")
            # If we can't create a placeholder, set to None to avoid errors
            self.sounds[sound_name] = None

    def play_sound(self, sound_name):
        if not AUDIO_AVAILABLE:
            return
        # Play a sound if it's loaded, not None, and sound is enabled
        if self.sound_enabled and sound_name in self.sounds and self.sounds[sound_name] is not None:
            try:
                # Set the volume before playing
                self.sounds[sound_name].set_volume(self.sound_volume)

                # Apply specific volume adjustments for certain sounds
                if sound_name == 'thrust':
                    # Lower the thrust sound volume to 70% of the current sound volume
                    # to prevent it from being too loud
                    self.sounds[sound_name].set_volume(self.sound_volume * 0.7)
                    # Use a dedicated channel for thrust sound (channel 1)
                    pygame.mixer.Channel(1).play(self.sounds[sound_name])
                    return
                elif sound_name == 'thrust_cooldown':
                    # Lower the thrust cooldown sound volume to 60% of the current sound volume
                    self.sounds[sound_name].set_volume(self.sound_volume * 0.6)
                    # Use a dedicated channel for thrust cooldown sound (channel 2)
                    pygame.mixer.Channel(2).play(self.sounds[sound_name])
                    return

                # For other sounds, find an available channel
                for i in range(3, 16):  # Use channels 3-15 for other sounds
                    channel = pygame.mixer.Channel(i)
                    if not channel.get_busy():
                        channel.play(self.sounds[sound_name])
                        break
                else:
                    # If all channels are busy, use channel 0 as fallback
                    pygame.mixer.Channel(0).play(self.sounds[sound_name])
            except Exception as e:
                print(f"Error playing sound {sound_name}: {e}")

    def load_music(self):
        if not AUDIO_AVAILABLE:
            self.available_music = {}
            logging.warning("Music disabled because the audio mixer is unavailable")
            return

        music_dir = MUSIC_DIR
        if not music_dir.exists():
            music_dir.mkdir(parents=True, exist_ok=True)
            print(f"Created music directory: {music_dir}")
            print("Expected files: menu_music.mp3, game_music.mp3, game_over.mp3")
            self.available_music = {}
            return

        # Define music files to load for different game states
        music_files = {
            'menu': ['menu_music.mp3', 'menu_music.ogg', 'menu_music.wav'],
            'game': ['game_music.mp3', 'game_music.ogg', 'game_music.wav'],
            'game_over': ['game_over.mp3', 'game_over_music.mp3', 'game_over.ogg', 'game_over_music.ogg', 'game_over.wav', 'game_over_music.wav']
        }

        # Check if music files exist (try multiple formats)
        self.available_music = {}
        for state, file_names in music_files.items():
            found = False
            for file_name in file_names:
                file_path = music_dir / file_name
                if file_path.exists():
                    self.available_music[state] = str(file_path)
                    found = True
                    print(f"Loaded music for {state} state: {file_path}")
                    break

            if not found:
                print(f"No music file found for {state} state. Tried: {', '.join(file_names)}")

        # If we have menu music but not game or game_over music, use menu music for all states
        if 'menu' in self.available_music and len(self.available_music) < 3:
            print("Using menu music for all game states")
            if 'game' not in self.available_music:
                self.available_music['game'] = self.available_music['menu']
            if 'game_over' not in self.available_music:
                self.available_music['game_over'] = self.available_music['menu']

        if not self.available_music:
            print("No music files found. Game will run without background music.")
            print("Add MP3, OGG, or WAV files to the 'music' directory to enable music.")

    def play_music(self, music_state):
        if not AUDIO_AVAILABLE:
            self.current_music = music_state
            return

        try:
            # Stop any currently playing music
            pygame.mixer.music.stop()
        except Exception as e:
            print(f"Error stopping music: {e}")

        # If we have no music files, just update the current_music state and return
        if not self.available_music:
            self.current_music = music_state
            return

        # If we have music for this state, play it
        if music_state in self.available_music:
            try:
                music_path = self.available_music[music_state]
                if os.path.exists(music_path):  # Double-check file still exists
                    pygame.mixer.music.load(music_path)
                    pygame.mixer.music.set_volume(self.music_volume)
                    pygame.mixer.music.play(-1)  # Loop indefinitely
                    print(f"Playing music: {music_path}")
                else:
                    print(f"Music file no longer exists: {music_path}")
                # Remove from available_music to prevent future attempts
                    del self.available_music[music_state]
                    # Try to use menu music as fallback if available
                    if music_state != 'menu' and 'menu' in self.available_music:
                        print(f"Falling back to menu music for {music_state} state")
                        return self.play_music('menu')
                self.current_music = music_state
            except Exception as e:
                print(f"Could not play music: {self.available_music[music_state]}")
                print(f"Error: {e}")
                # Set current_music anyway to prevent repeated attempts
                self.current_music = music_state

    def stop_music(self):
        if not AUDIO_AVAILABLE:
            self.current_music = None
            return
        try:
            pygame.mixer.music.stop()
        except:
            pass  # Ignore errors if music system isn't working
        self.current_music = None

    def set_music_volume(self, volume):
        # Set volume (0.0 to 1.0)
        self.music_volume = max(0.0, min(1.0, volume))

        # Only set the volume if music is available and playing
        if self.available_music and self.current_music:
            try:
                pygame.mixer.music.set_volume(self.music_volume)
            except:
                pass  # Ignore errors if music system isn't working

    def change_resolution(self, width, height):
        """Change the screen resolution and update all necessary game elements"""
        global SCREEN_WIDTH, SCREEN_HEIGHT

        # Store current state to recreate UI elements later
        current_state = self.state

        # Update global constants
        SCREEN_WIDTH = width
        SCREEN_HEIGHT = height

        # Update the screen
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)

        # Update the UI manager with the new resolution
        self.ui_manager.set_window_resolution((SCREEN_WIDTH, SCREEN_HEIGHT))

        # Clear all UI elements
        for menu in self.ui_elements:
            for element in self.ui_elements[menu]:
                element.kill()
            self.ui_elements[menu] = []

        # Rescale background image
        if self.has_background_image:
            self.background_image = pygame.transform.smoothscale(self.background_image, (SCREEN_WIDTH, SCREEN_HEIGHT))

        if hasattr(self, 'player') and self.player:
            self.player.sync_exact_position()

        # Force exit from the current state loop and re-enter to trigger UI recreation
        self._restore_state = current_state
        self.state = None

    def process_ui_events(self, event):
        """Process pygame_gui events"""
        if event.type == pygame.USEREVENT:
            if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                # Pause menu buttons
                if event.ui_element in self.ui_elements['pause_menu']:
                    index = self.ui_elements['pause_menu'].index(event.ui_element)
                    if index == 0:  # Resume Game
                        self.is_paused = False
                    elif index == 1:  # Options
                        self.resume_paused_after_menu = True
                        self.push_state(GameState.OPTIONS, "Pause menu: Options selected")
                    elif index == 2:  # Main Menu
                        self.clear_navigation()
                        self.replace_state(GameState.MAIN_MENU, "Pause menu: Main Menu selected")
                    elif index == 3:  # Help/Controls
                        self.resume_paused_after_menu = True
                        self.push_state(GameState.TUTORIAL, "Pause menu: Help/Controls selected")

                # Main menu buttons
                elif event.ui_element in self.ui_elements['main_menu']:
                    index = self.ui_elements['main_menu'].index(event.ui_element)
                    if index == 0:  # Start Game
                        self.clear_navigation()
                        self.new_game()
                        self.replace_state(GameState.PLAYING, "Main menu: Start Game selected")
                    elif index == 1:  # Select Profile
                        self.push_state(GameState.PROFILE_SELECT, "Main menu: Select Profile selected")
                    elif index == 2:  # Options
                        self.push_state(GameState.OPTIONS, "Main menu: Options selected")
                    elif index == 3:  # Tutorial
                        self.push_state(GameState.TUTORIAL, "Main menu: Tutorial selected")

                # Options menu buttons
                elif event.ui_element in self.ui_elements['options']:
                    index = self.ui_elements['options'].index(event.ui_element)
                    if index == 0:  # Music volume
                        # Toggle music volume between 0%, 25%, 50%, 75%, 100%
                        current_volume = int(self.music_volume * 100)
                        new_volume = (current_volume + 25) % 125
                        self.set_music_volume(new_volume / 100)
                        # Update button text
                        event.ui_element.set_text(f"Music: {new_volume}%")
                        self.save_settings()
                    elif index == 1:  # Sound FX
                        # Toggle sound effects volume between 0%, 25%, 50%, 75%, 100%
                        current_volume = int(self.sound_volume * 100)
                        if event.ui_element.text == "Sound FX: OFF":
                            # If currently OFF, set to 50%
                            new_volume = 50
                            self.sound_enabled = True
                        else:
                            # Cycle through volume levels
                            new_volume = (current_volume + 25) % 125
                            # If volume becomes 0, set sound_enabled to False
                            self.sound_enabled = (new_volume > 0)

                        # Update sound volume
                        self.sound_volume = new_volume / 100

                        # Update button text
                        if not self.sound_enabled:
                            event.ui_element.set_text("Sound FX: OFF")
                        else:
                            event.ui_element.set_text(f"Sound FX: {new_volume}%")
                        self.save_settings()
                    elif index == 2:  # Resolution
                        # Cycle through available resolutions
                        self.current_resolution_index = (self.current_resolution_index + 1) % len(self.available_resolutions)
                        new_width, new_height = self.available_resolutions[self.current_resolution_index]
                        # Update button text
                        event.ui_element.set_text(f"Resolution: {new_width}x{new_height}")
                        # Apply the new resolution
                        self.change_resolution(new_width, new_height)
                        self.save_settings()
                    elif index == 3:  # Difficulty
                        # Cycle through difficulty levels
                        self.current_difficulty_index = (self.current_difficulty_index + 1) % len(self.difficulty_levels)
                        self.difficulty = self.difficulty_levels[self.current_difficulty_index]
                        # Update button text
                        event.ui_element.set_text(f"Difficulty: {self.difficulty}")
                        self.apply_difficulty_settings()
                        self.save_settings()
                    elif index == 4:  # Performance Logging
                        # Toggle performance logging
                        self.performance_logging_enabled = not self.performance_logging_enabled
                        # Update button text
                        status = "ON" if self.performance_logging_enabled else "OFF"
                        event.ui_element.set_text(f"Performance Logging: {status}")
                        # Log the change
                        system_logger = logging.getLogger('cosmic.system')
                        system_logger.info(f"Performance logging {status}")
                        self.save_settings()
                    elif index == 5:  # Back
                        self.go_back(GameState.MAIN_MENU, "Options menu: Back selected")

                # Tutorial menu buttons
                elif event.ui_element in self.ui_elements['tutorial']:
                    # Back button
                    self.go_back(GameState.MAIN_MENU, "Tutorial: Back selected")

                # Upgrade shop buttons
                elif event.ui_element in self.ui_elements['upgrade_shop']:
                    # Back button is handled explicitly in show_upgrade_shop loop
                    index = self.ui_elements['upgrade_shop'].index(event.ui_element)
                    if index > 0:  # Skip back button
                            category = self.upgrade_categories[index - 1]
                            # Check if player has enough credits
                            current_level = self.upgrade_levels[category]
                            if current_level < len(self.upgrade_costs):
                                cost = self.upgrade_costs[current_level]
                                if self.credits >= cost:
                                    # Purchase upgrade
                                    self.credits -= cost
                                    self.upgrade_levels[category] += 1
                                    # Update button text
                                    event.ui_element.set_text(f"Upgrade {category} (Lvl {self.upgrade_levels[category]})")
                                    self.apply_difficulty_settings()

                # Profile select buttons
                elif event.ui_element in self.ui_elements['profile_select']:
                    index = self.ui_elements['profile_select'].index(event.ui_element)
                    if index == 0:  # Back button
                        self.go_back(GameState.MAIN_MENU, "Profile select: Back selected")
                    else:
                        # Find all profile buttons and delete buttons
                        profile_buttons = []
                        delete_buttons = []

                        # Skip the back button (index 0)
                        for i, element in enumerate(self.ui_elements['profile_select']):
                            if i == 0:  # Skip back button
                                continue

                            # Check if this is a profile button or delete button based on text
                            button_text = element.text
                            if "Delete" in button_text:
                                delete_buttons.append(i)
                            elif any(profile_name in button_text for profile_name in self.save_profiles):
                                profile_buttons.append(i)

                        # Check if clicked element is a profile button
                        if index in profile_buttons:
                            # Find which profile this button corresponds to
                            profile_index = profile_buttons.index(index)
                            self.current_save_profile = profile_index
                            self.pending_delete_profile = None

                            # Check if this profile has a save
                            self.refresh_profile_progression()
                            self.clear_navigation()
                            self.replace_state(GameState.MAIN_MENU, "Profile selected")

                        # Check if clicked element is a delete button
                        elif index in delete_buttons:
                            # Find which profile this delete button corresponds to
                            delete_index = delete_buttons.index(index)
                            profile_index = delete_index
                            if self.pending_delete_profile != profile_index:
                                self.pending_delete_profile = profile_index
                                event.ui_element.set_text("Confirm Delete")
                                return

                            # Delete the save files directly (no confirmation for simplicity)
                            profile_path = self.get_profile_path(profile_index)
                            save_file = os.path.join(profile_path, 'run_state.txt')
                            json_save_file = os.path.join(profile_path, SAVE_FILE_NAME)

                            if os.path.exists(save_file) or os.path.exists(json_save_file):
                                try:
                                    # Delete the run state file
                                    if os.path.exists(save_file):
                                        os.remove(save_file)
                                    if os.path.exists(json_save_file):
                                        os.remove(json_save_file)

                                    # Also delete other save files in the profile directory
                                    stats_file = os.path.join(profile_path, 'run_stats.txt')
                                    if os.path.exists(stats_file):
                                        os.remove(stats_file)

                                    upgrades_file = os.path.join(profile_path, 'ship_upgrades.txt')
                                    if os.path.exists(upgrades_file):
                                        os.remove(upgrades_file)

                                    skills_file = os.path.join(profile_path, 'skills.txt')
                                    if os.path.exists(skills_file):
                                        os.remove(skills_file)

                                    print(f"Deleted save files for profile {profile_index + 1}")

                                    # If this was the current profile, mark it as inactive
                                    if profile_index == self.current_save_profile:
                                        self.refresh_profile_progression()
                                    self.pending_delete_profile = None

                                    event.ui_element.disable()
                                except Exception as e:
                                    print(f"Error deleting save file: {e}")

    def draw_stars(self):
        # Draw the background image if available
        if hasattr(self, 'has_background_image') and self.has_background_image:
            self.screen.blit(self.background_image, (0, 0))

        # Draw stars in the background with parallax effect
        for layer_index, layer in enumerate(self.bg_layers):
            # Apply parallax effect based on layer depth
            # Deeper layers (higher index) move slower for parallax effect
            parallax_factor = 0.1 + (0.2 * (len(self.bg_layers) - layer_index - 1)) / len(self.bg_layers)

            for star in layer['stars']:
                x, y, size, brightness = star

                # Apply camera offset with parallax effect
                parallax_x = x + int(self.camera_offset_x * parallax_factor)
                parallax_y = y + int(self.camera_offset_y * parallax_factor)

                # Wrap stars around the screen
                parallax_x = parallax_x % SCREEN_WIDTH
                parallax_y = parallax_y % SCREEN_HEIGHT

                color = (brightness, brightness, brightness)
                pygame.draw.circle(self.screen, color, (int(parallax_x), int(parallax_y)), size)

                # Move stars downward at different speeds based on layer
                star[1] += layer['speed']

                # If star goes off screen, reset it to the top
                if star[1] > SCREEN_HEIGHT:
                    star[0] = random.randint(0, SCREEN_WIDTH)
                    star[1] = 0
                    star[2] = random.randint(*layer['size_range'])
                    star[3] = random.randint(*layer['color_range'])

                # Make stars twinkle slightly
                star[3] = max(layer['color_range'][0], min(layer['color_range'][1],
                                                         star[3] + random.randint(-5, 5)))

        # Draw the distant planet with parallax effect
        if hasattr(self, 'has_distant_planet') and self.has_distant_planet:
            # Move the planet slowly in the background
            self.planet_x += self.planet_speed * self.planet_direction

            # Apply camera offset with reduced parallax effect for distant planet
            planet_parallax_factor = 0.05  # Very small factor for distant objects
            planet_x = int(self.planet_x + self.camera_offset_x * planet_parallax_factor)
            planet_y = int(self.planet_y + self.camera_offset_y * planet_parallax_factor)

            # No reset logic - the planet will just move out of view
            # Only draw the planet if it's still visible on screen
            if planet_x > -self.planet_width and planet_x < SCREEN_WIDTH:
                # Draw the planet
                self.screen.blit(self.distant_planet, (planet_x, planet_y))

    def show_level_complete(self):
        # Show level completion message
        if self.show_level_message:
            # Define colors for notification panel (same as HUD panels)
            NOTIFICATION_BG_COLOR = (0, 0, 0, 160)  # Semi-transparent black
            NOTIFICATION_BORDER_COLOR = (200, 200, 200)  # Light gray
            NOTIFICATION_TITLE_COLOR = (255, 255, 200)  # Light yellow

            # Calculate panel dimensions based on screen size
            panel_width = int(SCREEN_WIDTH * 0.5)  # 50% of screen width
            panel_height = int(SCREEN_HEIGHT * 0.15)  # 15% of screen height
            panel_x = SCREEN_WIDTH // 2 - panel_width // 2
            panel_y = SCREEN_HEIGHT // 2 - panel_height // 2
            panel_rect = pygame.Rect(panel_x, panel_y, panel_width, panel_height)

            # Create a semi-transparent panel
            panel_surface = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
            panel_surface.fill(NOTIFICATION_BG_COLOR)
            self.screen.blit(panel_surface, panel_rect)
            pygame.draw.rect(self.screen, NOTIFICATION_BORDER_COLOR, panel_rect, 2)

            # Calculate text positions
            title_y = panel_y + int(panel_height * 0.3)
            subtitle_y = panel_y + int(panel_height * 0.7)

            # Draw level completion message with max width to ensure proper wrapping
            title_size = min(42, int(SCREEN_HEIGHT * 0.07))  # Scale font size based on screen height
            subtitle_size = min(22, int(SCREEN_HEIGHT * 0.035))

            self.draw_text(f"Level {self.level-1} Complete!", title_size, SCREEN_WIDTH // 2, title_y, 
                          color=NOTIFICATION_TITLE_COLOR, max_width=int(panel_width * 0.9))
            self.draw_text(f"Reach {int(self.xp_to_next_level)} XP to advance to level {self.level+1}", 
                          subtitle_size, SCREEN_WIDTH // 2, subtitle_y, 
                          max_width=int(panel_width * 0.9))

            # Check if message duration has passed
            if time.time() - self.level_message_time > self.level_message_duration:
                self.show_level_message = False

    def show_power_up_message_if_active(self):
        # Show power-up message if active
        if self.show_power_up_message:
            # Define colors for notification panel (same as HUD panels)
            NOTIFICATION_BG_COLOR = (0, 0, 0, 160)  # Semi-transparent black
            NOTIFICATION_BORDER_COLOR = (200, 200, 200)  # Light gray

            # Calculate panel dimensions based on screen size
            panel_width = int(SCREEN_WIDTH * 0.4)  # 40% of screen width
            panel_height = int(SCREEN_HEIGHT * 0.08)  # 8% of screen height
            panel_x = SCREEN_WIDTH // 2 - panel_width // 2
            panel_y = int(SCREEN_HEIGHT * 0.15)  # Position in top 15% of screen
            panel_rect = pygame.Rect(panel_x, panel_y, panel_width, panel_height)

            # Create a semi-transparent panel
            panel_surface = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
            panel_surface.fill(NOTIFICATION_BG_COLOR)
            self.screen.blit(panel_surface, panel_rect)
            pygame.draw.rect(self.screen, NOTIFICATION_BORDER_COLOR, panel_rect, 2)

            # Draw power-up message with max width to ensure proper wrapping
            message_size = min(22, int(SCREEN_HEIGHT * 0.035))
            message_y = panel_y + panel_height // 2
            self.draw_text(self.power_up_message, message_size, SCREEN_WIDTH // 2, message_y, 
                          color=YELLOW, max_width=int(panel_width * 0.9))

            # Check if message duration has passed
            if time.time() - self.power_up_message_time > self.power_up_message_duration:
                self.show_power_up_message = False

    def show_combo_message_if_active(self):
        # Show combo message if active
        if self.show_combo_message:
            # Define colors for notification panel (same as HUD panels)
            NOTIFICATION_BG_COLOR = (0, 0, 0, 160)  # Semi-transparent black
            NOTIFICATION_BORDER_COLOR = (200, 200, 200)  # Light gray

            # Calculate panel dimensions based on screen size
            panel_width = int(SCREEN_WIDTH * 0.4)  # 40% of screen width
            panel_height = int(SCREEN_HEIGHT * 0.08)  # 8% of screen height
            panel_x = SCREEN_WIDTH // 2 - panel_width // 2
            panel_y = int(SCREEN_HEIGHT * 0.25)  # Position in top 25% of screen
            panel_rect = pygame.Rect(panel_x, panel_y, panel_width, panel_height)

            # Create a semi-transparent panel
            panel_surface = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
            panel_surface.fill(NOTIFICATION_BG_COLOR)
            self.screen.blit(panel_surface, panel_rect)
            pygame.draw.rect(self.screen, NOTIFICATION_BORDER_COLOR, panel_rect, 2)

            # Draw combo message with max width to ensure proper wrapping
            message_size = min(22, int(SCREEN_HEIGHT * 0.035))
            message_y = panel_y + panel_height // 2
            self.draw_text(self.combo_message, message_size, SCREEN_WIDTH // 2, message_y, 
                          color=GREEN, max_width=int(panel_width * 0.9))

            # Check if message duration has passed
            if time.time() - self.combo_message_time > self.combo_message_duration:
                self.show_combo_message = False

    def show_hazard_destroyed_message_if_active(self):
        # Show hazard destroyed message if active
        if self.show_hazard_destroyed_message:
            # Define colors for notification panel (same as HUD panels)
            NOTIFICATION_BG_COLOR = (0, 0, 0, 160)  # Semi-transparent black
            NOTIFICATION_BORDER_COLOR = (200, 200, 200)  # Light gray

            # Calculate panel dimensions based on screen size
            panel_width = int(SCREEN_WIDTH * 0.4)  # 40% of screen width
            panel_height = int(SCREEN_HEIGHT * 0.08)  # 8% of screen height
            panel_x = SCREEN_WIDTH // 2 - panel_width // 2
            panel_y = int(SCREEN_HEIGHT * 0.35)  # Position in top 35% of screen
            panel_rect = pygame.Rect(panel_x, panel_y, panel_width, panel_height)

            # Create a semi-transparent panel
            panel_surface = pygame.Surface((panel_width, panel_height), pygame.SRCALPHA)
            panel_surface.fill(NOTIFICATION_BG_COLOR)
            self.screen.blit(panel_surface, panel_rect)
            pygame.draw.rect(self.screen, NOTIFICATION_BORDER_COLOR, panel_rect, 2)

            # Draw hazard destroyed message with max width to ensure proper wrapping
            message_size = min(22, int(SCREEN_HEIGHT * 0.035))
            message_y = panel_y + panel_height // 2
            self.draw_text(self.hazard_destroyed_message, message_size, SCREEN_WIDTH // 2, message_y, 
                          color=ORANGE, max_width=int(panel_width * 0.9))

            # Check if message duration has passed
            if time.time() - self.hazard_destroyed_message_time > self.hazard_destroyed_message_duration:
                self.show_hazard_destroyed_message = False

    def draw_text(self, text, size, x, y, color=WHITE, align="center", max_width=None, rect=None, max_lines=None):
        """
        Draw text on the screen with specified alignment and optional width limit
        align: "center" (default), "left", "right"
        max_width: if provided, text will be wrapped if it exceeds this width
        rect: optional pygame.Rect that constrains the text block
        """
        text = str(text)
        if rect is not None:
            rect = pygame.Rect(rect)
            max_width = rect.width
            max_lines = max_lines or max(1, rect.height // max(1, get_font(size).get_linesize()))
            size = fit_font_size(text, get_font, size, rect, min_size=12, max_lines=max_lines)
            x = {"left": rect.left, "right": rect.right}.get(align, rect.centerx)
            y = rect.top

        font = get_font(size)

        # Check if text needs to be wrapped
        if max_width and font.size(text)[0] > max_width:
            wrapped_lines = wrap_text(text, font, max_width)
            if max_lines is not None:
                wrapped_lines = wrapped_lines[:max_lines]

            # Use multiline text drawing for wrapped text
            return self.draw_multiline_text(wrapped_lines, size, x, y, color, align, max_width=max_width)

        # For single line text
        text_surface = font.render(text, True, color)
        text_rect = text_surface.get_rect()

        if align == "center":
            text_rect.midtop = (x, y)
        elif align == "left":
            text_rect.topleft = (x, y)
        elif align == "right":
            text_rect.topright = (x, y)

        # Ensure text stays within screen boundaries
        if text_rect.right > SCREEN_WIDTH:
            text_rect.right = SCREEN_WIDTH - 5
        if text_rect.left < 0:
            text_rect.left = 5
        if text_rect.bottom > SCREEN_HEIGHT:
            text_rect.bottom = SCREEN_HEIGHT - 5
        if text_rect.top < 0:
            text_rect.top = 5

        self.screen.blit(text_surface, text_rect)

        # Return the height of the rendered text for spacing calculations
        return text_rect.height

    def draw_text_in_rect(self, text, rect, size, color=WHITE, align="center", max_lines=None):
        """Draw wrapped/fitted text constrained to a rectangle."""
        return self.draw_text(text, size, rect.centerx, rect.top, color=color, align=align, rect=rect, max_lines=max_lines)

    def menu_layout(self, width_ratio=0.72, height_ratio=0.74, header=92, footer=64):
        metrics = layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT)
        panel_rect = centered_panel(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio, height_ratio)
        content_rect = inset_rect(panel_rect, metrics.panel_padding)
        header_rect, body_rect, footer_rect = split_vertical(
            content_rect,
            min(header, max(54, int(content_rect.height * 0.45))),
            min(footer, max(50, content_rect.height // 7)),
            metrics.gap,
        )
        return metrics, panel_rect, header_rect, body_rect, footer_rect

    def main_menu_layout(self):
        """Return stable main-menu regions for logo, save status, and actions."""
        metrics = layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT)
        panel_rect = centered_panel(SCREEN_WIDTH, SCREEN_HEIGHT, 0.58, 0.82)
        content_rect = inset_rect(panel_rect, metrics.panel_padding)
        version_rect = pygame.Rect(
            safe_area(SCREEN_WIDTH, SCREEN_HEIGHT).right - 170,
            safe_area(SCREEN_WIDTH, SCREEN_HEIGHT).bottom - 24,
            170,
            24,
        )

        logo_band_height = min(210, max(134, int(content_rect.height * 0.34)))
        status_height = min(92, max(78, int(content_rect.height * 0.16)))
        logo_band = pygame.Rect(content_rect.left, content_rect.top, content_rect.width, logo_band_height)
        status_rect = pygame.Rect(
            content_rect.centerx - min(420, content_rect.width) // 2,
            logo_band.bottom + metrics.gap,
            min(420, content_rect.width),
            status_height,
        )
        button_area = pygame.Rect(
            content_rect.left,
            status_rect.bottom + metrics.gap,
            content_rect.width,
            max(1, content_rect.bottom - status_rect.bottom - metrics.gap),
        )

        logo_image = load_image('gamelogo.png')
        logo_width = min(int(logo_band.width * 0.62), int(SCREEN_WIDTH * 0.34), logo_image.get_width())
        logo_height = int(logo_image.get_height() * (logo_width / logo_image.get_width()))
        title_height = max(26, min(34, logo_band.height // 5))
        max_logo_height = max(42, logo_band.height - title_height - metrics.small_gap)
        if logo_height > max_logo_height:
            logo_height = max_logo_height
            logo_width = int(logo_image.get_width() * (logo_height / logo_image.get_height()))
        logo_rect = pygame.Rect(0, 0, logo_width, logo_height)
        logo_rect.midtop = (logo_band.centerx, logo_band.top)
        title_rect = pygame.Rect(
            logo_band.left,
            logo_rect.bottom + metrics.small_gap,
            logo_band.width,
            max(24, logo_band.bottom - logo_rect.bottom - metrics.small_gap),
        )
        return metrics, panel_rect, logo_rect, title_rect, status_rect, button_area, version_rect

    def create_button_stack(self, bucket, labels, rect, max_width=320, align="center"):
        for element in self.ui_elements[bucket]:
            element.kill()
        self.ui_elements[bucket] = []

        metrics = layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT)
        buttons = vertical_stack(
            rect,
            len(labels),
            metrics.button_height,
            metrics.small_gap,
            max_width=min(max_width, rect.width),
            align=align,
        )
        for label, button_rect in zip(labels, buttons):
            button = pygame_gui.elements.UIButton(
                relative_rect=button_rect,
                text=label,
                manager=self.ui_manager,
            )
            self.ui_elements[bucket].append(button)
        return self.ui_elements[bucket]

    def draw_menu_header(self, panel_rect, header_rect, title, subtitle=None):
        title_rect = pygame.Rect(header_rect.left, header_rect.top, header_rect.width, max(36, header_rect.height // 2))
        self.draw_text_in_rect(title, title_rect, min(44, max(30, SCREEN_HEIGHT // 13)), UI_TITLE_COLOR, align="left", max_lines=1)
        if subtitle:
            subtitle_rect = pygame.Rect(header_rect.left, title_rect.bottom + 4, header_rect.width, header_rect.bottom - title_rect.bottom - 4)
            self.draw_text_in_rect(subtitle, subtitle_rect, min(20, max(15, SCREEN_HEIGHT // 36)), UI_MUTED_COLOR, align="left", max_lines=2)

    def draw_section_heading(self, rect, title, subtitle=None):
        """Draw a compact heading inside a content pane."""
        title_height = min(38, max(28, rect.height // 9))
        self.draw_text_in_rect(title, pygame.Rect(rect.left, rect.top, rect.width, title_height), 30, UI_TITLE_COLOR, align="left", max_lines=1)
        if subtitle:
            self.draw_text_in_rect(
                subtitle,
                pygame.Rect(rect.left, rect.top + title_height + 2, rect.width, 44),
                17,
                UI_MUTED_COLOR,
                align="left",
                max_lines=2,
            )

    def draw_card(self, rect, *, active=False, hover=False):
        fill = PALETTE.panel_strong if active else PALETTE.card_hover if hover else PALETTE.card
        border = PALETTE.accent if active else PALETTE.border_soft
        return draw_box(self.screen, pygame.Rect(rect), fill=fill, border=border, border_width=1, radius=7)

    def get_dashboard_body(self, shell_rect, content_rect):
        shell_inner = inset_rect(shell_rect, layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT).panel_padding)
        heading_rect = pygame.Rect(content_rect.left, shell_inner.top, content_rect.width, min(72, content_rect.height // 5))
        content_body = pygame.Rect(content_rect.left, heading_rect.bottom + 12, content_rect.width, max(0, content_rect.bottom - heading_rect.bottom - 12))
        return content_body.inflate(-14, -14)

    def draw_dashboard_shell(self, shell_rect, nav_rect, content_rect, title, subtitle=None, active_label=None):
        """Draw the shared management/station shell with a left rail."""
        draw_panel(self.screen, shell_rect.x, shell_rect.y, shell_rect.width, shell_rect.height)
        shell_inner = inset_rect(shell_rect, layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT).panel_padding)
        heading_rect = pygame.Rect(content_rect.left, shell_inner.top, content_rect.width, min(72, content_rect.height // 5))
        self.draw_section_heading(heading_rect, title, subtitle)

        nav_title = pygame.Rect(nav_rect.left, nav_rect.top, nav_rect.width, 28)
        self.draw_text_in_rect("Navigation", nav_title, 17, UI_MUTED_COLOR, align="left", max_lines=1)
        nav_items, nav_rects = self.dashboard_nav_rects(nav_rect)
        for label, item_rect in zip(nav_items, nav_rects):
            active = label == active_label
            self.draw_card(item_rect, active=active)
            self.draw_text_in_rect(label, item_rect.inflate(-16, -6), 17, UI_TEXT_COLOR if active else UI_MUTED_COLOR, align="left", max_lines=1)

        content_body = pygame.Rect(content_rect.left, heading_rect.bottom + 12, content_rect.width, max(0, content_rect.bottom - heading_rect.bottom - 12))
        draw_box(self.screen, content_body, fill=(16, 19, 26, 128), border=PALETTE.border_soft, radius=8)
        return content_body.inflate(-14, -14)

    def dashboard_nav_rects(self, nav_rect):
        nav_items = ["Station", "Upgrades", "Skills", "Crafting", "Sell", "Contracts"]
        rail_top = nav_rect.top + 36
        item_h = max(30, min(42, (nav_rect.bottom - rail_top) // max(1, len(nav_items))))
        return nav_items, [
            pygame.Rect(nav_rect.left, rail_top + index * item_h, nav_rect.width, item_h - 5)
            for index in range(len(nav_items))
        ]

    def create_dashboard_nav(self, nav_rect, active_label=None):
        """Create real clickable controls for the shared dashboard rail."""
        for element in self.ui_elements.get('dashboard_nav', []):
            element.kill()
        self.ui_elements['dashboard_nav'] = []
        nav_items, nav_rects = self.dashboard_nav_rects(nav_rect)
        for label, button_rect in zip(nav_items, nav_rects):
            button = pygame_gui.elements.UIButton(
                relative_rect=button_rect,
                text=label,
                manager=self.ui_manager,
            )
            if label == active_label:
                button.disable()
            self.ui_elements['dashboard_nav'].append(button)
        return self.ui_elements['dashboard_nav']

    def handle_dashboard_nav_event(self, event):
        """Route clicks from the shared station dashboard sidebar."""
        if event.type != pygame.USEREVENT or event.user_type != pygame_gui.UI_BUTTON_PRESSED:
            return False
        if event.ui_element not in self.ui_elements.get('dashboard_nav', []):
            return False

        label = event.ui_element.text
        routes = {
            "Station": GameState.HUB_STATION_MENU,
            "Upgrades": GameState.UPGRADE_SHOP,
            "Skills": GameState.SKILL_TREE,
            "Crafting": GameState.CRAFTING,
            "Sell": GameState.SELL_INVENTORY,
        }
        if label == "Contracts":
            self.dashboard_open_contract_board = True
            self.navigation_stack = [GameState.HUB_STATION_MENU]
            self.replace_state(GameState.HUB_STATION_MENU, "Dashboard nav: Contracts")
            return True

        target = routes.get(label)
        if target is None:
            return False
        if target == GameState.HUB_STATION_MENU:
            self.go_back(GameState.HUB_STATION_MENU, f"Dashboard nav: {label}")
        else:
            self.navigation_stack = [GameState.HUB_STATION_MENU]
            self.replace_state(target, f"Dashboard nav: {label}")
        return True

    def skill_tree_button_size(self, tree_rect):
        """Keep skill nodes wide on large screens, but compact enough to avoid row collisions."""
        row_counts = {}
        for skill in self.skills.values():
            row_counts[skill.y_pos] = row_counts.get(skill.y_pos, 0) + 1
        densest_row = max(row_counts.values(), default=1)
        gap = max(8, layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT).small_gap)
        available_width = max(1, tree_rect.width - gap * 2 - gap * (densest_row - 1))
        button_width = min(180, max(108, available_width // densest_row))
        return button_width, 40, gap

    def skill_tree_node_rects(self, tree_rect, button_width, button_height, gap):
        rects = {}
        rows = {}
        for skill_id, skill in self.skills.items():
            x_pos = int(tree_rect.left + (skill.x_pos / 100) * tree_rect.width)
            y_pos = int(tree_rect.top + (skill.y_pos / 100) * tree_rect.height)
            rect = pygame.Rect(
                x_pos - button_width // 2,
                y_pos - button_height // 2,
                button_width,
                button_height,
            )
            rect.clamp_ip(tree_rect.inflate(-gap * 2, -gap * 2))
            rects[skill_id] = rect
            rows.setdefault(skill.y_pos, []).append(skill_id)

        for row_skill_ids in rows.values():
            row_skill_ids.sort(key=lambda skill_id: rects[skill_id].centerx)
            next_left = tree_rect.left + gap
            for skill_id in row_skill_ids:
                rect = rects[skill_id]
                if rect.left < next_left:
                    rect.left = next_left
                next_left = rect.right + gap

            overflow = rects[row_skill_ids[-1]].right - (tree_rect.right - gap)
            if overflow > 0:
                for skill_id in row_skill_ids:
                    rects[skill_id].x -= overflow

        return rects

    def show_developer_stats(self):
        """
        Display developer statistics when enabled (toggled with F3)
        Shows FPS, object counts, player position, and other useful debugging information
        """
        if not self.show_dev_stats:
            return

        # Calculate average FPS
        avg_fps = sum(self.fps_values) / max(len(self.fps_values), 1)

        # Define panel dimensions and position
        panel_width = int(SCREEN_WIDTH * 0.25)  # 25% of screen width
        panel_height = int(SCREEN_HEIGHT * 0.4)  # 40% of screen height
        panel_x = SCREEN_WIDTH - panel_width - 10  # Right side of screen with 10px margin
        panel_y = 10  # Top of screen with 10px margin

        # Draw the panel with title
        panel_rect, content_y = draw_panel(
            self.screen, 
            panel_x, 
            panel_y, 
            panel_width, 
            panel_height, 
            title="DEVELOPER STATS", 
            gradient=True
        )

        # Content positioning
        text_x = panel_rect.left + 10  # Left-aligned text with 10px padding
        line_height = 20  # Height of each line of text
        current_y = content_y + 5  # Start 5px below the title

        # Prepare stats text
        stats = [
            f"FPS: {avg_fps:.1f}",
            f"Ticks/sec: {FPS}",
            f"Resolution: {SCREEN_WIDTH}x{SCREEN_HEIGHT}",
            "",
            f"Objects:",
            f"  Debris: {len(self.debris)}",
            f"  Hazards: {len(self.hazards)}",
            f"  Power-ups: {len(self.power_ups)}",
            f"  Projectiles: {len(self.projectiles)}",
            f"  Total: {len(self.all_sprites)}",
            "",
            f"Player:",
            f"  Position: ({self.player.rect.centerx:.0f}, {self.player.rect.centery:.0f})",
            f"  Velocity: ({self.player.velocity_x:.1f}, {self.player.velocity_y:.1f})",
            f"  Health: {self.player.health}/{self.player.max_health}",
            f"  Fuel: {self.player.fuel:.0f}/{self.player.max_fuel}",
            "",
            f"Game:",
            f"  Level: {self.level}",
            f"  XP: {self.xp}/{self.xp_to_next_level}",
            f"  Difficulty: {self.difficulty}"
        ]

        # Draw each line of text
        for line in stats:
            self.draw_text(line, 16, text_x, current_y, color=WHITE, align="left")
            current_y += line_height

    def draw_station_indicator(self):
        """
        Draw a yellow arrow at the edge of the screen pointing toward the nearest space station
        Only shown when the station is off-screen
        """
        # Check if hub station exists
        if not self.hub_station or not hasattr(self.hub_station, 'rect') or not hasattr(self.player, 'rect'):
            return

        # Calculate direction vector from player to hub station
        dx = self.hub_station.rect.centerx - self.player.rect.centerx
        dy = self.hub_station.rect.centery - self.player.rect.centery

        # Calculate distance
        distance = math.sqrt(dx*dx + dy*dy)

        # Skip if station is too close
        if distance < 450:  # Increased to match the larger station size (4.5x)
            return

        # Normalize the direction vector
        if distance > 0:
            dx /= distance
            dy /= distance

        # Calculate screen position of hub station with camera offset
        screen_x = self.hub_station.rect.centerx + int(self.camera_offset_x)
        screen_y = self.hub_station.rect.centery + int(self.camera_offset_y)

        # Check if hub station is off-screen
        off_screen = (
            screen_x < 0 or 
            screen_x > SCREEN_WIDTH or 
            screen_y < 0 or 
            screen_y > SCREEN_HEIGHT
        )

        # Only draw indicator if station is off-screen
        if off_screen:
            # Calculate angle to hub station
            angle = math.atan2(dy, dx)

            # Calculate position at edge of screen
            # Add a small margin (20 pixels) from the edge
            margin = 20

            # Start with player's position on screen (center of screen due to camera centering)
            indicator_x = SCREEN_WIDTH // 2
            indicator_y = SCREEN_HEIGHT // 2

            # Calculate the edge of the player's sprite, not the center
            # Use the direction vector to determine which edge to use
            player_radius = self.player.rect.width // 2  # Assuming player sprite is roughly circular
            edge_offset_x = dx * player_radius
            edge_offset_y = dy * player_radius

            # Adjust the starting point to be at the edge of the player sprite
            indicator_x += int(edge_offset_x)
            indicator_y += int(edge_offset_y)

            # Calculate maximum distance from center to edge in the direction of the angle
            if abs(dx) > 0.001:  # Avoid division by zero
                slope = dy / dx
                # Check intersection with left or right edge
                if dx > 0:  # Station is to the right
                    edge_x = SCREEN_WIDTH - margin
                else:  # Station is to the left
                    edge_x = margin

                edge_y = SCREEN_HEIGHT // 2 + slope * (edge_x - SCREEN_WIDTH // 2)

                # Check if this point is within the screen height
                if 0 <= edge_y <= SCREEN_HEIGHT:
                    indicator_x = edge_x
                    indicator_y = edge_y

            if indicator_y <= margin or indicator_y >= SCREEN_HEIGHT - margin:
                # Use top or bottom edge instead
                if dy > 0:  # Station is below
                    edge_y = SCREEN_HEIGHT - margin
                else:  # Station is above
                    edge_y = margin

                if abs(dx) > 0.001:  # Avoid division by zero
                    edge_x = SCREEN_WIDTH // 2 + (edge_y - SCREEN_HEIGHT // 2) / slope

                    # Check if this point is within the screen width
                    if 0 <= edge_x <= SCREEN_WIDTH:
                        indicator_x = edge_x
                        indicator_y = edge_y

            # Draw the arrow
            arrow_size = 15
            arrow_color = YELLOW

            # Draw the arrow head (triangle)
            points = []

            # Calculate the three points of the triangle
            # The first point is at the indicator position, pointing toward the station
            points.append((indicator_x, indicator_y))

            # The other two points form the base of the triangle
            # Perpendicular to the direction vector
            perp_x = -dy
            perp_y = dx

            # Second point
            points.append((
                indicator_x - dx * arrow_size - perp_x * arrow_size * 0.5,
                indicator_y - dy * arrow_size - perp_y * arrow_size * 0.5
            ))

            # Third point
            points.append((
                indicator_x - dx * arrow_size + perp_x * arrow_size * 0.5,
                indicator_y - dy * arrow_size + perp_y * arrow_size * 0.5
            ))

            # Draw the filled triangle
            pygame.draw.polygon(self.screen, arrow_color, points)

            # Draw a small circle at the indicator position for better visibility
            pygame.draw.circle(self.screen, arrow_color, (int(indicator_x), int(indicator_y)), 3)

    def draw_multiline_text(self, lines, size, x, y, color=WHITE, align="center", line_spacing=1.2, max_width=None):
        """
        Draw multiple lines of text with proper spacing
        lines: list of strings to display
        line_spacing: multiplier for space between lines (1.0 = no extra space)
        max_width: if provided, each line will be wrapped if it exceeds this width
        Returns the total height of all rendered text
        """
        current_y = y
        total_height = 0
        processed_lines = []

        # First, process all lines to handle wrapping if needed
        for line in lines:
            if max_width:
                font = get_font(size)
                if font.size(line)[0] > max_width:
                    # This line needs wrapping
                    from .ui import wrap_text
                    processed_lines.extend(wrap_text(line, font, max_width))
                else:
                    processed_lines.append(line)
            else:
                processed_lines.append(line)

        # Now draw all processed lines
        for line in processed_lines:
            # Use the updated draw_text method which handles boundary checking
            line_height = self.draw_text(line, size, x, current_y, color, align)
            current_y += int(line_height * line_spacing)
            total_height += line_height

            # Check if we're going off the bottom of the screen
            if current_y > SCREEN_HEIGHT - line_height:
                break  # Stop rendering if we're going off screen

        # Add the extra spacing between lines to the total height
        if len(processed_lines) > 1:
            total_height += int(total_height * (line_spacing - 1) * (len(processed_lines) - 1) / len(processed_lines))

        return total_height

    def show_hub_station_prompt_if_in_range(self):
        """
        Check if player is within interaction range of the hub station
        and display the prompt if needed
        """
        # Check if hub station exists
        if not self.hub_station or not hasattr(self.hub_station, 'rect') or not hasattr(self.player, 'rect'):
            return

        # Calculate distance between player and hub station
        dx = self.player.rect.centerx - self.hub_station.rect.centerx
        dy = self.player.rect.centery - self.hub_station.rect.centery
        distance = math.sqrt(dx*dx + dy*dy)

        # Define interaction range
        interaction_range = 400  # Increased to match the larger station size

        # Check if player is within interaction range
        if distance < interaction_range:
            # Draw a light interaction ring around the station in screen space.
            station_center = (
                int(self.hub_station.rect.centerx + self.camera_offset_x),
                int(self.hub_station.rect.centery + self.camera_offset_y),
            )
            pulse = int(5 * math.sin(pygame.time.get_ticks() * 0.006))
            pygame.draw.circle(self.screen, (70, 230, 140), station_center, interaction_range + pulse, 1)
            pygame.draw.circle(self.screen, (20, 120, 80), station_center, max(8, interaction_range - 16), 1)

            # Check for key press to interact
            keys = pygame.key.get_pressed()
            if keys[pygame.K_e]:
                # Only interact if we haven't recently interacted (to prevent multiple activations)
                current_time = time.time()
                if current_time - getattr(self, 'last_station_interaction', 0) > 0.5:
                    self.last_station_interaction = current_time

                    try:
                        # Save game progress and run state
                        self.save_upgrades()
                        self.save_run_state()

                        # Show a message about saving
                        self.show_power_up_message = True
                        self.power_up_message = "Progress saved at space station!"
                        self.power_up_message_time = current_time

                        # Store player's original invincibility state and make player invincible
                        self.player.original_invincible_state = self.player.invincible
                        self.player.invincible = True

                        self.push_state(GameState.HUB_STATION_MENU, "Station interaction")
                    except Exception as e:
                        logging.error(f"Error during hub station interaction: {str(e)}", exc_info=True)

    def draw_vacuum_range(self):
        """Draw the active vacuum pull radius around the player."""
        if not getattr(self.player, 'vacuum_active', False):
            return
        center = (
            int(self.player.rect.centerx + self.camera_offset_x),
            int(self.player.rect.centery + self.camera_offset_y),
        )
        radius = int(max(self.player.rect.width, self.player.rect.height) / 2 + self.player.vacuum_range)
        pulse = int(4 * math.sin(pygame.time.get_ticks() * 0.01))
        pygame.draw.circle(self.screen, (80, 190, 255), center, max(4, radius + pulse), 1)
        pygame.draw.circle(self.screen, (20, 95, 150), center, max(4, radius // 2), 1)

    def get_hub_station_prompt(self):
        if not self.hub_station or not hasattr(self.hub_station, 'rect') or not hasattr(self.player, 'rect'):
            return None
        dx = self.player.rect.centerx - self.hub_station.rect.centerx
        dy = self.player.rect.centery - self.hub_station.rect.centery
        if math.sqrt(dx * dx + dy * dy) < 400:
            return "Press E to access Space Station"
        return None

    def draw_notification_stack(self):
        """Draw transient gameplay messages in one reserved lane."""
        now = time.time()
        messages = []

        if self.show_level_message:
            if now - self.level_message_time <= self.level_message_duration:
                messages.append((f"Level {self.level - 1} Complete!", UI_POSITIVE_COLOR))
            else:
                self.show_level_message = False

        if self.show_power_up_message:
            if now - self.power_up_message_time <= self.power_up_message_duration:
                messages.append((self.power_up_message, YELLOW))
            else:
                self.show_power_up_message = False

        if self.show_combo_message:
            if now - self.combo_message_time <= self.combo_message_duration:
                messages.append((self.combo_message, UI_HIGHLIGHT_COLOR))
            else:
                self.show_combo_message = False

        if self.show_hazard_destroyed_message:
            if now - self.hazard_destroyed_message_time <= self.hazard_destroyed_message_duration:
                messages.append((self.hazard_destroyed_message, ORANGE))
            else:
                self.show_hazard_destroyed_message = False

        station_prompt = self.get_hub_station_prompt()
        if station_prompt:
            messages.append((station_prompt, WHITE))

        if not messages:
            return

        metrics = layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT)
        lane_width = min(int(SCREEN_WIDTH * 0.52), 560)
        item_height = max(34, int(SCREEN_HEIGHT * 0.048))
        lane_rect = pygame.Rect(
            SCREEN_WIDTH // 2 - lane_width // 2,
            metrics.margin,
            lane_width,
            min(len(messages), 4) * (item_height + metrics.small_gap),
        )
        for index, (message, color) in enumerate(messages[:4]):
            rect = pygame.Rect(lane_rect.left, lane_rect.top + index * (item_height + metrics.small_gap), lane_rect.width, item_height)
            draw_box(self.screen, rect, fill=(18, 21, 29, 220), border=PALETTE.border_soft, radius=7)
            self.draw_text_in_rect(message, rect.inflate(-metrics.gap * 2, -6), 20, color=color, max_lines=1)

    def game_hud_layout(self):
        metrics = layout_metrics(SCREEN_WIDTH, SCREEN_HEIGHT)
        area = safe_area(SCREEN_WIDTH, SCREEN_HEIGHT)
        bar_height = max(16, min(22, int(SCREEN_HEIGHT * 0.022)))
        left_width = min(360, max(285, int(SCREEN_WIDTH * 0.24)))
        left_height = max(158, min(188, int(SCREEN_HEIGHT * 0.19)))
        right_width = min(360, max(290, int(SCREEN_WIDTH * 0.23)))
        right_height = max(218, min(250, int(SCREEN_HEIGHT * 0.27)))
        left_rect = pygame.Rect(area.left, area.bottom - left_height, left_width, left_height)
        right_rect = pygame.Rect(area.right - right_width, area.top, right_width, right_height)
        return metrics, area, bar_height, left_rect, right_rect

    def draw_game_hud(self):
        """Compact in-game HUD with reserved corners and short labels."""
        metrics, area, bar_height, left_rect, right_rect = self.game_hud_layout()
        draw_panel(self.screen, left_rect.x, left_rect.y, left_rect.width, left_rect.height, title=None, gradient=True)
        content = inset_rect(left_rect, metrics.small_gap)
        label_width = 54
        bar_width = content.width - label_width - metrics.small_gap
        rows = [
            ("Hull", max(0, min(1, self.player.health / max(1, self.player.max_health))), "health"),
            ("Fuel", max(0, min(1, self.player.fuel / max(1, self.player.max_fuel))), "fuel"),
            ("Heat", max(0, min(1, self.player.engine_heat / max(1, self.player.max_engine_heat))), "heat"),
        ]
        current_y = content.top
        for label, value, scheme in rows:
            self.draw_text_in_rect(label, pygame.Rect(content.left, current_y - 3, label_width, bar_height + 8), 18, UI_TEXT_COLOR, align="left", max_lines=1)
            draw_status_bar(
                self.screen,
                content.left + label_width + metrics.small_gap,
                current_y,
                bar_width,
                bar_height,
                value,
                color_scheme=scheme,
                label=None,
            )
            current_y += bar_height + metrics.small_gap + 2

        angle_rad = math.radians(self.player.angle)
        facing_x = -math.sin(angle_rad)
        facing_y = -math.cos(angle_rad)
        directional_speed = self.player.velocity_x * facing_x + self.player.velocity_y * facing_y
        speed_in_ms = directional_speed * 10
        speed_color = GREEN if abs(speed_in_ms) < 17 else YELLOW if abs(speed_in_ms) < 33 else RED
        speed_label = f"Speed {int(speed_in_ms)} m/s"
        if getattr(self.player, 'is_drift_braking', False):
            speed_label += "  Brake"
        self.draw_text_in_rect(speed_label, pygame.Rect(content.left, current_y, content.width, 24), 18, speed_color, align="left", max_lines=1)
        current_y += 26
        current_ammo = self.player.current_ammo_type
        ammo_count = self.player.ammo[current_ammo]
        ammo_color = GREEN if ammo_count > 10 else YELLOW if ammo_count > 3 else RED
        self.draw_text_in_rect(f"Ammo {current_ammo.title()} ({ammo_count})", pygame.Rect(content.left, current_y, content.width, 24), 18, ammo_color, align="left", max_lines=1)

        draw_panel(self.screen, right_rect.x, right_rect.y, right_rect.width, right_rect.height, title=None, gradient=True)
        mission = inset_rect(right_rect, metrics.small_gap)
        self.draw_text_in_rect(f"Credits {self.credits}", pygame.Rect(mission.left, mission.top, mission.width, 26), 20, YELLOW, align="left", max_lines=1)
        self.draw_text_in_rect(f"Level {self.level}", pygame.Rect(mission.left, mission.top + 27, mission.width, 24), 18, UI_TEXT_COLOR, align="left", max_lines=1)
        xp_percentage = min(1.0, self.xp / max(1, self.xp_to_next_level))
        draw_status_bar(self.screen, mission.left, mission.top + 58, mission.width, bar_height, xp_percentage, color_scheme="xp", label=None)
        self.draw_text_in_rect(f"XP {int(self.xp)}/{int(self.xp_to_next_level)}", pygame.Rect(mission.left, mission.top + 58, mission.width, bar_height), 15, UI_TEXT_COLOR, max_lines=1)
        sector = self.get_current_sector()
        contract = getattr(self, 'active_contract', None)
        self.draw_text_in_rect(sector['name'], pygame.Rect(mission.left, mission.top + 88, mission.width, 24), 18, UI_HIGHLIGHT_COLOR, align="left", max_lines=1)
        if contract:
            progress = int(contract.get('progress', 0))
            target = int(contract.get('target', 1))
            objective = contract['title']
            if contract.get('item_type'):
                objective = f"{objective}: {contract['item_type'].replace('_', ' ').title()}"
            self.draw_text_in_rect("Contract", pygame.Rect(mission.left, mission.top + 118, mission.width, 20), 15, UI_MUTED_COLOR, align="left", max_lines=1)
            self.draw_text_in_rect(objective, pygame.Rect(mission.left, mission.top + 140, mission.width, 28), 17, UI_TEXT_COLOR, align="left", max_lines=1)
            draw_status_bar(self.screen, mission.left, mission.top + 174, mission.width, bar_height, progress / max(1, target), color_scheme="default", label=None)
            self.draw_text_in_rect(f"{progress}/{target}", pygame.Rect(mission.left, mission.top + 174, mission.width, bar_height), 15, WHITE, max_lines=1)
        if getattr(self, 'active_sector_event', None):
            event_name = self.active_sector_event['name']
            self.draw_text_in_rect(event_name, pygame.Rect(mission.left, right_rect.bottom - metrics.small_gap - 22, mission.width, 20), 15, ORANGE, align="left", max_lines=1)

        if self.player.active_power_ups:
            effects = ", ".join([f"{power_type.title()} {int(duration)}s" for power_type, duration in self.player.active_power_ups.items()])
            effects_rect = pygame.Rect(area.centerx - 190, area.bottom - 40, 380, 34)
            draw_box(self.screen, effects_rect, fill=(18, 21, 29, 220), border=PALETTE.border_soft, radius=7)
            self.draw_text_in_rect(effects, effects_rect.inflate(-12, -4), 16, UI_POSITIVE_COLOR, max_lines=1)

    def ensure_save_directories(self):
        """Ensure that the profiles directory and profile subdirectories exist"""
        try:
            profile_root = profiles_dir()
            profile_root.mkdir(parents=True, exist_ok=True)

            # Create profile subdirectories if they don't exist
            for i in range(len(self.save_profiles)):
                profile_dir = profile_root / f'profile{i+1}'
                if not profile_dir.exists():
                    profile_dir.mkdir()
                    logging.info(f"Created directory for {self.save_profiles[i]}")
        except Exception as e:
            logging.error(f"Error creating save directories: {str(e)}", exc_info=True)
            print(f"Error creating save directories: {e}")

    def get_profile_path(self, profile_index=None):
        """Get the path to the current profile directory or a specified profile"""
        if profile_index is None:
            profile_index = self.current_save_profile
        return str(profiles_dir() / f'profile{profile_index+1}')

    def get_save_json_path(self, profile_index=None):
        """Get the primary JSON save path for the current or specified profile."""
        return os.path.join(self.get_profile_path(profile_index), SAVE_FILE_NAME)

    def is_save_data_playable(self, data):
        """Return whether a JSON save represents a live run that can continue."""
        if not data:
            return False
        player_data = data.get('player', {})
        if not isinstance(player_data, dict):
            return False
        try:
            health = int(player_data.get('health', 0))
            fuel = float(player_data.get('fuel', 0))
        except (TypeError, ValueError):
            return False
        return health > 0 and fuel > 0

    def has_active_save(self, profile_index=None):
        """Return True only for saves that can resume into active gameplay."""
        json_save_file = self.get_save_json_path(profile_index)
        if os.path.exists(json_save_file):
            return self.is_save_data_playable(self.read_save_json(profile_index))

        profile_path = self.get_profile_path(profile_index)
        legacy_save_file = os.path.join(profile_path, 'run_state.txt')
        return os.path.exists(legacy_save_file)

    def read_save_json(self, profile_index=None):
        """Read a profile JSON save, returning an empty dict if it is missing or invalid."""
        save_path = self.get_save_json_path(profile_index)
        if not os.path.exists(save_path):
            return {}
        try:
            with open(save_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logging.error(f"Error reading JSON save {save_path}: {e}", exc_info=True)
            return {}

    def build_save_data(self):
        """Build the versioned JSON save payload for the current profile."""
        player_data = {}
        if hasattr(self, 'player') and self.player:
            player_data = {
                'health': self.player.health,
                'max_health': self.player.max_health,
                'fuel': self.player.fuel,
                'max_fuel': self.player.max_fuel,
                'x': self.player.rect.centerx,
                'y': self.player.rect.centery,
                'velocity_x': self.player.velocity_x,
                'velocity_y': self.player.velocity_y,
                'angle': self.player.angle,
                'inventory': self.player.inventory.slots,
                'components': self.player.components,
                'ammo': self.player.ammo,
                'current_ammo_type': self.player.current_ammo_type,
            }

        return {
            'schema_version': SAVE_SCHEMA_VERSION,
            'game_version': VERSION,
            'profile': self.current_save_profile,
            'run': {
                'level': self.level,
                'debris_count': self.debris_count,
                'debris_target': self.debris_target,
                'credits': self.credits,
                'xp': self.xp,
                'xp_to_next_level': self.xp_to_next_level,
                'junk_collected': self.junk_collected,
                'current_sector_id': getattr(self, 'current_sector_id', 'open_orbit'),
                'active_contract': getattr(self, 'active_contract', None),
                'available_contracts': getattr(self, 'available_contracts', []),
                'contract_streak': getattr(self, 'contract_streak', 0),
                'hub_station': {
                    'x': self.hub_station.rect.centerx,
                    'y': self.hub_station.rect.centery,
                } if self.hub_station else None,
                'market_multipliers': getattr(self, 'market_multipliers', {}),
                'market_trends': getattr(self, 'market_trends', {}),
            },
            'player': player_data,
            'upgrades': {
                'levels': self.upgrade_levels,
                'categories': self.upgrade_categories,
            },
            'skills': {
                'unlocked': [skill_id for skill_id, skill in self.skills.items() if skill.unlocked],
            },
            'settings': self.build_settings_data(),
            'run_stats': self.run_stats,
        }

    def write_save_json(self):
        """Write the primary JSON save file."""
        try:
            self.ensure_save_directories()
            save_path = self.get_save_json_path()
            save_data = self.build_save_data()
            with open(save_path, 'w') as f:
                json.dump(save_data, f, indent=2)
            self.save_profile_active = self.is_save_data_playable(save_data)
            return True
        except Exception as e:
            logging.error(f"Error writing JSON save: {e}", exc_info=True)
            print(f"Error writing JSON save: {e}")
            return False

    def build_settings_data(self):
        """Return current user-facing settings in serializable form."""
        return {
            'music_volume': getattr(self, 'music_volume', 0.5),
            'sound_volume': getattr(self, 'sound_volume', 0.5),
            'sound_enabled': getattr(self, 'sound_enabled', True),
            'resolution': [SCREEN_WIDTH, SCREEN_HEIGHT],
            'difficulty': getattr(self, 'difficulty', 'Normal'),
            'performance_logging_enabled': getattr(self, 'performance_logging_enabled', True),
        }

    def apply_settings_data(self, settings, change_display=True):
        """Apply persisted user settings."""
        if not settings:
            return

        self.sound_volume = max(0.0, min(1.0, float(settings.get('sound_volume', self.sound_volume))))
        self.sound_enabled = bool(settings.get('sound_enabled', self.sound_enabled))
        self.performance_logging_enabled = bool(settings.get('performance_logging_enabled', self.performance_logging_enabled))

        difficulty = settings.get('difficulty', self.difficulty)
        if difficulty in self.difficulty_levels:
            self.difficulty = difficulty
            self.current_difficulty_index = self.difficulty_levels.index(difficulty)

        music_volume = max(0.0, min(1.0, float(settings.get('music_volume', self.music_volume))))
        self.set_music_volume(music_volume)

        resolution = settings.get('resolution')
        if (
            change_display and isinstance(resolution, list) and len(resolution) == 2
            and tuple(resolution) in self.available_resolutions
        ):
            self.current_resolution_index = self.available_resolutions.index(tuple(resolution))
            if tuple(resolution) != (SCREEN_WIDTH, SCREEN_HEIGHT):
                self.change_resolution(*tuple(resolution))

    def load_settings(self):
        """Load global settings, falling back to profile settings if present."""
        data = {}
        settings_path = settings_file()
        if settings_path.exists():
            try:
                with open(settings_path, 'r') as f:
                    data = json.load(f)
            except Exception as e:
                logging.error(f"Error loading {settings_path}: {e}", exc_info=True)

        if not data:
            data = self.read_save_json().get('settings', {})

        self.apply_settings_data(data)

    def save_settings(self):
        """Persist global settings and mirror them into the active profile save."""
        try:
            settings_path = settings_file()
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            with open(settings_path, 'w') as f:
                json.dump(self.build_settings_data(), f, indent=2)
            if hasattr(self, 'player') and self.player:
                self.write_save_json()
        except Exception as e:
            logging.error(f"Error saving settings: {e}", exc_info=True)

    def fluctuate_market(self):
        """Randomize/fluctuate market price multipliers for debris types."""
        import random
        if not hasattr(self, 'market_multipliers') or not self.market_multipliers:
            self.market_multipliers = {
                'satellite': 1.0,
                'space_junk': 1.0,
                'iron_refinery': 1.0,
                'meteorite_iron': 1.0
            }
        if not hasattr(self, 'market_trends') or not self.market_trends:
            self.market_trends = {
                'satellite': 0,
                'space_junk': 0,
                'iron_refinery': 0,
                'meteorite_iron': 0
            }
            
        for key in self.market_multipliers.keys():
            old_val = self.market_multipliers[key]
            new_val = round(random.uniform(0.5, 2.2), 2)
            self.market_multipliers[key] = new_val
            if new_val > old_val:
                self.market_trends[key] = 1
            elif new_val < old_val:
                self.market_trends[key] = -1
            else:
                self.market_trends[key] = 0
        logging.info(f"Market fluctuated: {self.market_multipliers}")

    def apply_gravity_wells(self, dt):
        """Apply attractive gravitational forces and damage from active singularities."""
        if not hasattr(self, 'gravity_wells') or not self.gravity_wells:
            return
            
        frame_scale = get_frame_scale(dt)
        
        # We also want to clean up wells that are too far from the player to prevent leaks
        for well in list(self.gravity_wells):
            p_dx = self.player.rect.centerx - well.rect.centerx
            p_dy = self.player.rect.centery - well.rect.centery
            p_dist = math.sqrt(p_dx*p_dx + p_dy*p_dy)
            
            # If well is way too far away, kill it
            if p_dist > max(SCREEN_WIDTH, SCREEN_HEIGHT) * 2.5:
                well.kill()
                continue
                
            # Apply pull force to the player
            if p_dist < well.radius:
                if p_dist < 40:
                    now = time.time()
                    last_damage_time = getattr(well, 'last_player_damage_time', 0)
                    can_apply_damage = (
                        not self.player.invincible
                        and now - last_damage_time >= 0.75
                    )
                    if can_apply_damage:
                        well.last_player_damage_time = now
                    if can_apply_damage and self.player.take_damage(log_ignored=False):
                        self.play_sound('damage')
                        # Energy repulsion knockback flings player outward
                        pull_dir_x = p_dx / max(1, p_dist)
                        pull_dir_y = p_dy / max(1, p_dist)
                        self.player.velocity_x = pull_dir_x * 4.5
                        self.player.velocity_y = pull_dir_y * 4.5
                        
                        if self.player.health <= 0:
                            self.play_sound('game_over')
                            self.game_over_reason = "out_of_health"
                            self.clear_navigation()
                            self.replace_state(GameState.GAME_OVER, "Gravity well destroyed player")
                
                # Apply gravitational pull to player velocity (balanced maximum of 0.40)
                pull_dir_x = p_dx / max(1, p_dist)
                pull_dir_y = p_dy / max(1, p_dist)
                force = (1.0 - (p_dist / well.radius)) * 0.40
                self.player.velocity_x -= pull_dir_x * force * frame_scale
                self.player.velocity_y -= pull_dir_y * force * frame_scale
                
            # Apply pull force to debris
            for debris in list(self.debris):
                d_dx = well.rect.centerx - debris.rect.centerx
                d_dy = well.rect.centery - debris.rect.centery
                d_dist = math.sqrt(d_dx*d_dx + d_dy*d_dy)
                
                if d_dist < well.radius:
                    if d_dist < 30:
                        # 60% chance to spawn/eject a refined debris chunk
                        if random.random() < 0.6:
                            # 40% chance meteorite_iron, 60% chance standard types [0-3]
                            is_meteorite = random.random() < 0.4
                            type_idx = 4 if is_meteorite else random.randint(0, 3)
                            
                            chunk = Debris(player=None, difficulty=self.difficulty)
                            chunk.game = self
                            chunk.debris_type = chunk.DEBRIS_TYPES[type_idx]
                            chunk.scale = random.uniform(*chunk.debris_type['scale_range'])
                            chunk.value = chunk.debris_type['value']
                            chunk.original_image = load_image(chunk.debris_type['image'], scale=chunk.scale)
                            chunk.image = chunk.original_image.copy()
                            chunk.rect = chunk.image.get_rect()
                            chunk.hitbox = chunk.rect.inflate(-int(chunk.rect.width * 0.2), -int(chunk.rect.height * 0.2))
                            chunk.rect.center = well.rect.center
                            chunk.exact_x = float(chunk.rect.x)
                            chunk.exact_y = float(chunk.rect.y)
                            
                            # Eject outward at high speed
                            angle = random.uniform(0, 2 * math.pi)
                            speed = random.uniform(3.0, 5.0)
                            chunk.velocity_x = math.cos(angle) * speed
                            chunk.velocity_y = math.sin(angle) * speed
                            chunk.rotation = random.uniform(0, 360)
                            chunk.rotation_speed = random.uniform(-2, 2)
                            
                            self.all_sprites.add(chunk)
                            self.debris.add(chunk)
                            self.entity_spawn_count["debris"] += 1
                            
                        debris.kill()
                        self.entity_despawn_count["debris"] += 1
                    else:
                        pull_dir_x = d_dx / max(1, d_dist)
                        pull_dir_y = d_dy / max(1, d_dist)
                        force = (1.0 - (d_dist / well.radius)) * well.pull_strength * 4.0
                        debris.exact_x += pull_dir_x * force * frame_scale
                        debris.exact_y += pull_dir_y * force * frame_scale
                        debris.rect.x = int(debris.exact_x)
                        debris.rect.y = int(debris.exact_y)
                        
            # Apply pull force to hazards
            for hazard in list(self.hazards):
                h_dx = well.rect.centerx - hazard.rect.centerx
                h_dy = well.rect.centery - hazard.rect.centery
                h_dist = math.sqrt(h_dx*h_dx + h_dy*h_dy)
                
                if h_dist < well.radius:
                    if h_dist < 30:
                        is_asteroid = getattr(hazard, 'is_asteroid', False)
                        self.destroy_hazard(hazard)
                        if is_asteroid:
                            self.play_sound('damage')
                    else:
                        pull_dir_x = h_dx / max(1, h_dist)
                        pull_dir_y = h_dy / max(1, h_dist)
                        force = (1.0 - (h_dist / well.radius)) * well.pull_strength * 3.0
                        hazard.exact_x += pull_dir_x * force * frame_scale
                        hazard.exact_y += pull_dir_y * force * frame_scale
                        hazard.rect.x = int(hazard.exact_x)
                        hazard.rect.y = int(hazard.exact_y)
                        
            # Apply pull force to projectiles
            for proj in self.projectiles:
                pr_dx = well.rect.centerx - proj.rect.centerx
                pr_dy = well.rect.centery - proj.rect.centery
                pr_dist = math.sqrt(pr_dx*pr_dx + pr_dy*pr_dy)
                
                if pr_dist < well.radius:
                    if pr_dist < 30:
                        proj.kill()
                    else:
                        pull_dir_x = pr_dx / max(1, pr_dist)
                        pull_dir_y = pr_dy / max(1, pr_dist)
                        force = (1.0 - (pr_dist / well.radius)) * well.pull_strength * 6.0
                        proj.velocity_x += pull_dir_x * force * frame_scale
                        proj.velocity_y += pull_dir_y * force * frame_scale

    def apply_json_save_data(self, data):
        """Apply a versioned JSON save payload to the current in-memory game."""
        if not data:
            return False
        if not self.is_save_data_playable(data):
            logging.info("Ignoring non-playable save data for profile %s", self.current_save_profile + 1)
            self.save_profile_active = False
            return False

        run_data = data.get('run', {})
        self.market_multipliers = run_data.get('market_multipliers', {
            'satellite': 1.0,
            'space_junk': 1.0,
            'iron_refinery': 1.0,
            'meteorite_iron': 1.0
        })
        self.market_trends = run_data.get('market_trends', {
            'satellite': 0,
            'space_junk': 0,
            'iron_refinery': 0,
            'meteorite_iron': 0
        })
        self.level = int(run_data.get('level', self.level))
        self.debris_count = int(run_data.get('debris_count', self.debris_count))
        self.debris_target = int(run_data.get('debris_target', self.debris_target))
        self.credits = int(run_data.get('credits', self.credits))
        self.xp = int(run_data.get('xp', self.xp))
        self.xp_to_next_level = run_data.get('xp_to_next_level', self.xp_to_next_level)
        self.junk_collected.update(run_data.get('junk_collected', {}))
        self.current_sector_id = run_data.get('current_sector_id', getattr(self, 'current_sector_id', 'open_orbit'))
        self.contract_streak = int(run_data.get('contract_streak', getattr(self, 'contract_streak', 0)))
        saved_contract = run_data.get('active_contract')
        self.available_contracts = run_data.get('available_contracts', getattr(self, 'available_contracts', []))
        if isinstance(saved_contract, dict):
            self.active_contract = saved_contract
            self.debris_count = int(saved_contract.get('progress', self.debris_count))
            self.debris_target = int(saved_contract.get('target', self.debris_target))
        elif not getattr(self, 'active_contract', None):
            self.assign_next_contract()

        upgrade_levels = data.get('upgrades', {}).get('levels', {})
        for category in self.upgrade_categories:
            if category in upgrade_levels:
                self.upgrade_levels[category] = int(upgrade_levels[category])

        unlocked_skills = set(data.get('skills', {}).get('unlocked', []))
        for skill_id, skill in self.skills.items():
            skill.unlocked = skill_id in unlocked_skills

        player_data = data.get('player', {})
        if hasattr(self, 'player') and self.player and player_data:
            self.player.health = int(player_data.get('health', self.player.health))
            self.player.max_health = int(player_data.get('max_health', self.player.max_health))
            self.player.fuel = float(player_data.get('fuel', self.player.fuel))
            self.player.max_fuel = float(player_data.get('max_fuel', self.player.max_fuel))
            self.player.rect.centerx = int(player_data.get('x', self.player.rect.centerx))
            self.player.rect.centery = int(player_data.get('y', self.player.rect.centery))
            self.player.velocity_x = float(player_data.get('velocity_x', self.player.velocity_x))
            self.player.velocity_y = float(player_data.get('velocity_y', self.player.velocity_y))
            self.player.angle = float(player_data.get('angle', self.player.angle))
            self.player.hitbox.center = self.player.rect.center
            self.player.sync_exact_position()

            inventory_slots = player_data.get('inventory')
            if isinstance(inventory_slots, list):
                self.player.inventory.slots = inventory_slots[:len(self.player.inventory.slots)]
                while len(self.player.inventory.slots) < 8:
                    self.player.inventory.slots.append(None)

            self.player.components.update(player_data.get('components', {}))
            self.player.ammo.update(player_data.get('ammo', {}))
            if player_data.get('current_ammo_type') in self.player.ammo:
                self.player.current_ammo_type = player_data['current_ammo_type']

        hub_data = run_data.get('hub_station')
        if hub_data:
            if self.hub_station:
                self.hub_station.kill()
            self.hub_station = HubStation(int(hub_data.get('x', SCREEN_WIDTH // 2)), int(hub_data.get('y', SCREEN_HEIGHT // 2)))
            self.all_sprites.add(self.hub_station)
            self.hub_stations.add(self.hub_station)

        if data.get('run_stats'):
            self.run_stats.update(data['run_stats'])

        settings = data.get('settings')
        if settings:
            self.apply_settings_data(settings, change_display=False)

        self.save_profile_active = True
        return True

    def load_upgrades(self):
        """Load ship upgrades and credits from file"""
        try:
            self.credits = 0
            self.upgrade_levels = {category: 0 for category in self.upgrade_categories}
            save_data = self.read_save_json()
            if save_data:
                run_data = save_data.get('run', {})
                self.credits = int(run_data.get('credits', self.credits))
                upgrade_levels = save_data.get('upgrades', {}).get('levels', {})
                for category in self.upgrade_categories:
                    if category in upgrade_levels:
                        self.upgrade_levels[category] = int(upgrade_levels[category])
                return

            # Get the path to the current profile's upgrades file
            profile_path = self.get_profile_path()
            upgrades_path = os.path.join(profile_path, 'ship_upgrades.txt')

            if os.path.exists(upgrades_path):
                with open(upgrades_path, 'r') as f:
                    lines = f.readlines()
                    if len(lines) >= 1:
                        # First line is credits amount
                        self.credits = int(lines[0].strip())

                    if len(lines) >= 2:
                        # Second line contains upgrade levels
                        upgrade_data = lines[1].strip().split(',')
                        if len(upgrade_data) == len(self.upgrade_categories):
                            for i, category in enumerate(self.upgrade_categories):
                                self.upgrade_levels[category] = int(upgrade_data[i])
        except Exception as e:
            print(f"Error loading ship upgrades: {e}")
            self.credits = 0
            self.upgrade_levels = {category: 0 for category in self.upgrade_categories}

    def load_skills(self):
        """Load unlocked skills from file"""
        try:
            # Reset all skills to unlocked=False
            for skill in self.skills.values():
                skill.unlocked = False

            save_data = self.read_save_json()
            if save_data:
                unlocked_skill_ids = save_data.get('skills', {}).get('unlocked', [])
                for skill_id in unlocked_skill_ids:
                    if skill_id in self.skills:
                        self.skills[skill_id].unlocked = True
                return

            # Get the path to the current profile's skills file
            profile_path = self.get_profile_path()
            skills_path = os.path.join(profile_path, 'skills.txt')

            if os.path.exists(skills_path):
                with open(skills_path, 'r') as f:
                    content = f.read().strip()
                    if content:
                        unlocked_skill_ids = content.split(',')
                        for skill_id in unlocked_skill_ids:
                            if skill_id in self.skills:
                                self.skills[skill_id].unlocked = True
        except Exception as e:
            print(f"Error loading skills: {e}")
            # Reset all skills to unlocked=False
            for skill in self.skills.values():
                skill.unlocked = False

    def refresh_profile_progression(self):
        """Reload profile-scoped progression after profile selection or deletion."""
        self.save_profile_active = self.has_active_save()
        self.load_upgrades()
        self.load_skills()
        if hasattr(self, 'player') and self.player:
            self.apply_difficulty_settings(refill_health=False, refill_fuel=False)

    def load_run_state(self):
        """Load the saved run state for roguelike progression"""
        try:
            save_data = self.read_save_json()
            if save_data and self.apply_json_save_data(save_data):
                return True

            # Get the path to the current profile's run state file
            profile_path = self.get_profile_path()
            save_file = os.path.join(profile_path, 'run_state.txt')

            if os.path.exists(save_file):
                with open(save_file, 'r') as f:
                    lines = f.readlines()

                    # First line: basic game state
                    if len(lines) >= 1:
                        game_state = lines[0].strip().split(',')
                        if len(game_state) >= 3:
                            self.level = int(game_state[0])
                            self.debris_count = int(game_state[1])
                            self.debris_target = int(game_state[2])

                    # Second line: player state
                    if len(lines) >= 2 and self.player:
                        player_state = lines[1].strip().split(',')
                        if len(player_state) >= 9:  # Updated to account for XP and angle
                            self.player.health = int(player_state[0])
                            self.player.fuel = float(player_state[1])
                            self.credits = int(player_state[2])
                            self.xp = int(player_state[3])

                            # Position and movement
                            x = int(player_state[4])
                            y = int(player_state[5])
                            self.player.rect.centerx = x
                            self.player.rect.centery = y
                            self.player.velocity_x = float(player_state[6])
                            self.player.velocity_y = float(player_state[7])
                            self.player.angle = float(player_state[8])

                            # Update hitbox position
                            self.player.hitbox.center = self.player.rect.center
                            self.player.sync_exact_position()

                    # Third line: junk collected stats
                    if len(lines) >= 3:
                        junk_stats = lines[2].strip().split(',')
                        for stat in junk_stats:
                            if ':' in stat:
                                key, value = stat.split(':')
                                if key in self.junk_collected:
                                    self.junk_collected[key] = int(value)

                    # Fourth line: hub station position
                    if len(lines) >= 4:
                        hub_pos = lines[3].strip().split(',')
                        if len(hub_pos) >= 2:
                            x = int(hub_pos[0])
                            y = int(hub_pos[1])

                            # Only create a new hub station if coordinates are valid
                            if x != 0 and y != 0:
                                # Remove existing hub station if any
                                if self.hub_station:
                                    self.hub_station.kill()

                                # Create new hub station at saved position
                                self.hub_station = HubStation(x, y)
                                self.all_sprites.add(self.hub_station)
                                self.hub_stations.add(self.hub_station)

                # Mark this profile as active
                self.save_profile_active = True
                return True  # Successfully loaded run state

        except Exception as e:
            print(f"Error loading run state: {e}")

        return False  # Failed to load run state or file doesn't exist

    def update_run_statistics(self):
        """Update and save run statistics"""
        try:
            # Ensure save directories exist
            self.ensure_save_directories()

            # Update current run statistics
            self.run_stats['highest_level'] = max(self.run_stats['highest_level'], self.level)
            self.run_stats['best_run_level'] = max(self.run_stats['best_run_level'], self.level)

            # Cumulative debris/credit totals are finalized once at game over.
            # During saves we only update best/current run style values.
            self.run_stats['best_run_credits'] = max(self.run_stats['best_run_credits'], self.credits)

            # Get the path to the current profile's run stats file
            profile_path = self.get_profile_path()
            stats_file = os.path.join(profile_path, 'run_stats.txt')

            # Save run statistics to file
            with open(stats_file, 'w') as f:
                # First line: general stats
                f.write(f"{self.run_stats['total_runs']},{self.run_stats['highest_level']},{self.run_stats['total_debris_collected']}\n")

                # Second line: credits stats
                f.write(f"{self.run_stats['total_credits']},{self.run_stats['total_hazards_destroyed']}\n")

                # Third line: best run stats
                f.write(f"{self.run_stats['best_run_credits']},{self.run_stats['best_run_level']},{self.run_stats['current_run_id']}\n")

        except Exception as e:
            print(f"Error updating run statistics: {e}")

    def load_run_statistics(self):
        """Load run statistics from file"""
        try:
            # Get the path to the current profile's run stats file
            profile_path = self.get_profile_path()
            stats_file = os.path.join(profile_path, 'run_stats.txt')

            if os.path.exists(stats_file):
                with open(stats_file, 'r') as f:
                    lines = f.readlines()

                    # First line: general stats
                    if len(lines) >= 1:
                        stats = lines[0].strip().split(',')
                        if len(stats) >= 3:
                            self.run_stats['total_runs'] = int(stats[0])
                            self.run_stats['highest_level'] = int(stats[1])
                            self.run_stats['total_debris_collected'] = int(stats[2])

                    # Second line: credits stats
                    if len(lines) >= 2:
                        stats = lines[1].strip().split(',')
                        if len(stats) >= 2:
                            self.run_stats['total_credits'] = int(stats[0])
                            self.run_stats['total_hazards_destroyed'] = int(stats[1])

                    # Third line: best run stats
                    if len(lines) >= 3:
                        stats = lines[2].strip().split(',')
                        if len(stats) >= 3:
                            self.run_stats['best_run_credits'] = int(stats[0])
                            self.run_stats['best_run_level'] = int(stats[1])
                            self.run_stats['current_run_id'] = int(stats[2])

                return True
        except Exception as e:
            print(f"Error loading run statistics: {e}")

        return False

    def save_upgrades(self):
        """Save ship upgrades and credits to file"""
        try:
            # Ensure save directories exist
            self.ensure_save_directories()
            self.write_save_json()

            # Get the path to the current profile's upgrades file
            profile_path = self.get_profile_path()
            upgrades_path = os.path.join(profile_path, 'ship_upgrades.txt')

            with open(upgrades_path, 'w') as f:
                # First line: credits amount
                f.write(f"{self.credits}\n")

                # Second line: upgrade levels
                upgrade_data = ','.join(str(self.upgrade_levels[category]) for category in self.upgrade_categories)
                f.write(f"{upgrade_data}\n")
        except Exception as e:
            print(f"Error saving ship upgrades: {e}")

    def save_skills(self):
        """Save unlocked skills to file"""
        try:
            # Ensure save directories exist
            self.ensure_save_directories()
            self.write_save_json()

            # Get the path to the current profile's skills file
            profile_path = self.get_profile_path()
            skills_path = os.path.join(profile_path, 'skills.txt')

            with open(skills_path, 'w') as f:
                # Write unlocked skills as a comma-separated list
                unlocked_skills = [skill_id for skill_id, skill in self.skills.items() if skill.unlocked]
                f.write(','.join(unlocked_skills))
        except Exception as e:
            print(f"Error saving skills: {e}")

    def save_run_state(self):
        """Save the current run state for roguelike progression"""
        try:
            # Ensure save directories exist
            self.ensure_save_directories()
            self.write_save_json()

            # Get the path to the current profile's run state file
            profile_path = self.get_profile_path()
            save_file = os.path.join(profile_path, 'run_state.txt')

            with open(save_file, 'w') as f:
                # First line: basic game state
                f.write(f"{self.level},{self.debris_count},{self.debris_target}\n")

                # Second line: player state
                player_state = f"{self.player.health},{self.player.fuel},{self.credits},{self.xp}"
                player_state += f",{self.player.rect.centerx},{self.player.rect.centery}"
                player_state += f",{self.player.velocity_x},{self.player.velocity_y},{self.player.angle}"
                f.write(f"{player_state}\n")

                # Third line: junk collected stats
                junk_stats = ','.join(f"{k}:{v}" for k, v in self.junk_collected.items())
                f.write(f"{junk_stats}\n")

                # Fourth line: hub station position
                if self.hub_station:
                    f.write(f"{self.hub_station.rect.centerx},{self.hub_station.rect.centery}\n")
                else:
                    f.write("0,0\n")

            # Mark this profile as active
            self.save_profile_active = True

            # Save run statistics
            self.update_run_statistics()
            self.write_save_json()

        except Exception as e:
            print(f"Error saving run state: {e}")

    def show_main_menu(self):
        """Show the main menu with interactive buttons"""
        # Play menu music if not already playing
        if self.current_music != 'menu':
            self.play_music('menu')

        # Change "Start Game" to "Continue Game" if there's a save file
        start_button_text = "Continue Game" if self.save_profile_active else "Start Game"
        button_texts = [start_button_text, "Select Profile", "Options", "Tutorial"]
        metrics, menu_bg_rect, logo_rect, title_rect, info_rect, button_area, version_rect = self.main_menu_layout()
        self.create_button_stack('main_menu', button_texts, button_area, max_width=min(340, button_area.width), align="center")

        # Main menu loop
        running = True
        while running and self.state == GameState.MAIN_MENU:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key for menu navigation
                if self.handle_escape_key(event):
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                self.process_ui_events(event)

                # Check if state has changed
                if self.state != GameState.MAIN_MENU:
                    running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            # No need to fill the screen as the background image will be drawn by draw_stars
            self.draw_stars()  # Draw starry background
            draw_panel(self.screen, menu_bg_rect.x, menu_bg_rect.y, menu_bg_rect.width, menu_bg_rect.height)

            # Load and display the game logo
            logo_image = load_image('gamelogo.png')
            logo_scaled = get_scaled_image(logo_image, logo_rect.width, logo_rect.height)

            # Draw the logo
            self.screen.blit(logo_scaled, logo_rect)

            # Draw a tagline with proper scaling and wrapping
            self.draw_text_in_rect("Cosmic Cleanup", title_rect, 28, UI_TITLE_COLOR, max_lines=1)

            self.draw_card(info_rect)
            status = "Active save ready" if self.save_profile_active else "No active run"
            self.draw_text_in_rect(status, pygame.Rect(info_rect.left + 18, info_rect.top + 14, info_rect.width - 36, 26), 22, UI_TITLE_COLOR, max_lines=1)
            self.draw_text_in_rect(
                f"Profile: {self.save_profiles[self.current_save_profile]}",
                pygame.Rect(info_rect.left + 18, info_rect.top + 44, info_rect.width - 36, 24),
                18,
                UI_MUTED_COLOR,
                max_lines=1,
            )

            # Draw version info at the bottom of the screen with relative positioning
            version_text = f"Version {VERSION}"
            self.draw_text_in_rect(version_text, version_rect, 14, UI_MUTED_COLOR, align="right", max_lines=1)

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_options_menu(self):
        """Show the options menu with interactive buttons"""
        # Prepare sound FX button text based on current settings
        sound_fx_text = "Sound FX: OFF" if not self.sound_enabled else f"Sound FX: {int(self.sound_volume * 100)}%"

        # Prepare performance logging button text
        perf_logging_text = "Performance Logging: ON" if self.performance_logging_enabled else "Performance Logging: OFF"

        button_texts = [
            f"Music: {int(self.music_volume * 100)}%", 
            sound_fx_text, 
            f"Resolution: {self.available_resolutions[self.current_resolution_index][0]}x{self.available_resolutions[self.current_resolution_index][1]}", 
            f"Difficulty: {self.difficulty}",
            perf_logging_text,
            "Back"
        ]
        metrics, options_bg_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.68, 0.78, header=104, footer=10)
        self.create_button_stack('options', button_texts, body_rect, max_width=420)

        # Options menu loop
        running = True
        while running and self.state == GameState.OPTIONS:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key for menu navigation
                if self.handle_escape_key(event):
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                self.process_ui_events(event)

                # Check if state has changed
                if self.state != GameState.OPTIONS:
                    running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            # No need to fill the screen as the background image will be drawn by draw_stars
            self.draw_stars()
            draw_panel(self.screen, options_bg_rect.x, options_bg_rect.y, options_bg_rect.width, options_bg_rect.height)
            self.draw_menu_header(options_bg_rect, header_rect, "OPTIONS", "Adjust game settings")

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_tutorial(self):
        """Show the tutorial screen"""
        metrics, text_bg_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.78, 0.78, header=92, footer=58)
        self.create_button_stack('tutorial', ["Back"], footer_rect, max_width=220)

        # Tutorial menu loop
        running = True
        while running and self.state == GameState.TUTORIAL:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key for menu navigation
                if self.handle_escape_key(event):
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                self.process_ui_events(event)

                # Check if state has changed
                if self.state != GameState.TUTORIAL:
                    running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            # No need to fill the screen as the background image will be drawn by draw_stars
            self.draw_stars()  # Draw starry background
            draw_panel(self.screen, text_bg_rect.x, text_bg_rect.y, text_bg_rect.width, text_bg_rect.height)
            self.draw_menu_header(text_bg_rect, header_rect, "HOW TO PLAY")

            # Draw tutorial text
            tutorial_lines = [
                "You are a space janitor tasked with cleaning up space debris.",
                "Use ARROW KEYS or WASD to move your ship.",
                "Use SHIFT for emergency boost and CTRL for drift brake.",
                "Dock at stations to pick contracts and bank progress.",
                "Sectors have different risks, rewards, and temporary events.",
                "Collect debris to earn XP and Credits to advance levels.",
                "Avoid hazards that will damage your ship.",
                "Watch your fuel level - maneuvering and harder routes burn fuel.",
                "Collect yellow fuel tanks to replenish your fuel.",
                "Collect power-ups for special abilities:",
                "- SHIELD (cyan) protects from one hit",
                "- VACUUM RANGE (orange) extends collection range",
                "Collect debris quickly to build combos for bonus XP and Credits!"
            ]

            # Draw the multiline text with proper spacing
            self.draw_multiline_text(
                tutorial_lines, 
                min(22, max(16, SCREEN_HEIGHT // 34)),
                body_rect.centerx,
                body_rect.top,
                WHITE, 
                "center", 
                1.18,
                max_width=body_rect.width
            )

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_game_over(self):
        # Update run statistics before ending the run
        self.update_run_statistics()

        # Implement permadeath: delete the current save profile's save files
        profile_path = self.get_profile_path()
        save_file = os.path.join(profile_path, 'run_state.txt')
        json_save_file = os.path.join(profile_path, SAVE_FILE_NAME)

        if os.path.exists(save_file) or os.path.exists(json_save_file):
            try:
                # Delete the run state file
                if os.path.exists(save_file):
                    os.remove(save_file)
                if os.path.exists(json_save_file):
                    os.remove(json_save_file)

                # Also delete other save files in the profile directory
                stats_file = os.path.join(profile_path, 'run_stats.txt')
                if os.path.exists(stats_file):
                    os.remove(stats_file)

                upgrades_file = os.path.join(profile_path, 'ship_upgrades.txt')
                if os.path.exists(upgrades_file):
                    os.remove(upgrades_file)

                skills_file = os.path.join(profile_path, 'skills.txt')
                if os.path.exists(skills_file):
                    os.remove(skills_file)

                print(f"Save files deleted for profile {self.current_save_profile + 1} (permadeath)")
                # Mark this profile as inactive
                self.save_profile_active = False
            except Exception as e:
                print(f"Error deleting save files: {e}")

        # Increment total runs counter
        self.run_stats['total_runs'] += 1
        self.run_stats['current_run_id'] += 1
        self.run_stats['total_debris_collected'] += sum(self.junk_collected.values())
        self.run_stats['total_credits'] += self.credits

        # Reset best run tracking for next run
        self.run_stats['best_run_level'] = 0
        self.run_stats['best_run_credits'] = 0

        # Save updated run statistics
        self.update_run_statistics()

        metrics, gameover_bg_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.74, 0.74, header=104, footer=68)
        continue_button = pygame_gui.elements.UIButton(
            relative_rect=action_bar(footer_rect, 1, 220, metrics.button_height, metrics.small_gap)[0],
            text="Continue",
            manager=self.ui_manager,
        )

        # Play game over music if not already playing
        if self.current_music != 'game_over':
            self.play_music('game_over')

        waiting = True
        while waiting:
            time_delta = self.clock.tick(FPS) / 1000.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.VIDEORESIZE:
                    self.change_resolution(event.w, event.h)

                # Check for escape key to return to main menu
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    waiting = False
                    self.save_upgrades()  # Save upgrades when returning to main menu
                    self.clear_navigation()
                    self.replace_state(GameState.MAIN_MENU, "Game over dismissed with Escape")

                self.ui_manager.process_events(event)
                if event.type == pygame.USEREVENT and event.user_type == pygame_gui.UI_BUTTON_PRESSED and event.ui_element == continue_button:
                    waiting = False
                    self.save_upgrades()  # Save upgrades when returning to main menu
                    self.clear_navigation()
                    self.replace_state(GameState.MAIN_MENU, "Game over continue selected")

            self.ui_manager.update(time_delta)

            # Draw the game over screen
            # No need to fill the screen as the background image will be drawn by draw_stars
            self.draw_stars()  # Draw starry background
            draw_panel(self.screen, gameover_bg_rect.x, gameover_bg_rect.y, gameover_bg_rect.width, gameover_bg_rect.height)
            self.draw_menu_header(gameover_bg_rect, header_rect, "Run Ended", "Summary of the completed run")

            # Display reason for game over
            reason_y = body_rect.top
            if self.game_over_reason == "out_of_fuel":
                reason = "You ran out of fuel."
            elif self.game_over_reason == "out_of_health":
                reason = "Your ship was destroyed."
            else:
                reason = "The run is complete."
            self.draw_text_in_rect(reason, pygame.Rect(body_rect.left, reason_y, body_rect.width, 34), 26, RED, align="left", max_lines=1)

            summary_rect = pygame.Rect(body_rect.left, reason_y + 48, body_rect.width, 76)
            self.draw_card(summary_rect)
            self.draw_text_in_rect("Credits Earned", pygame.Rect(summary_rect.left + 16, summary_rect.top + 12, summary_rect.width - 32, 22), 16, UI_MUTED_COLOR, align="left", max_lines=1)
            self.draw_text_in_rect(str(self.credits), pygame.Rect(summary_rect.left + 16, summary_rect.top + 34, summary_rect.width - 32, 32), 28, YELLOW, align="left", max_lines=1)

            stats_box_rect = pygame.Rect(body_rect.left, summary_rect.bottom + metrics.gap, body_rect.width, body_rect.bottom - summary_rect.bottom - metrics.gap)
            self.draw_card(stats_box_rect)

            # Draw stats title
            stats_y = stats_box_rect.top + 12
            self.draw_text_in_rect("Junk Collected", pygame.Rect(stats_box_rect.left + 16, stats_y, stats_box_rect.width - 32, 24), 22, UI_TITLE_COLOR, align="left", max_lines=1)
            stats_y += 36

            # Convert stats to a list of strings
            stats_lines = [
                f"Satellites: {self.junk_collected['satellite']}",
                f"Fuel Tanks: {self.junk_collected['fuel_tank']}",
                f"Space Junk: {self.junk_collected['space_junk']}",
                f"Iron Refineries: {self.junk_collected['iron_refinery']}",
                f"Meteorite Iron: {self.junk_collected.get('meteorite_iron', 0)}"
            ]

            # Draw the stats with proper spacing
            self.draw_multiline_text(
                stats_lines,
                18,
                stats_box_rect.left + 16,
                stats_y,
                WHITE,
                "left",
                1.25,
                max_width=stats_box_rect.width - 32
            )

            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

        continue_button.kill()

    def apply_difficulty_settings(self, refill_health=False, refill_fuel=False):
        """Apply game parameter adjustments based on difficulty level"""
        # Default values (Normal difficulty)
        debris_spawn_interval = 1000  # ms
        hazard_spawn_interval = 2000  # ms
        base_fuel_depletion = 1.0
        thrust_fuel_depletion = 3.0
        heat_increase_rate = 10.0
        heat_decrease_rate = 5.0
        player_health = 3

        # Adjust parameters based on difficulty
        if self.difficulty == "Easy":
            debris_spawn_interval = 1200  # Slower debris spawn
            hazard_spawn_interval = 2500  # Slower hazard spawn
            base_fuel_depletion = 0.7     # Less fuel consumption
            thrust_fuel_depletion = 2.0   # Less thrust fuel consumption
            heat_increase_rate = 8.0      # Slower heat increase
            heat_decrease_rate = 7.0      # Faster heat decrease
            player_health = 4             # More health
        elif self.difficulty == "Hard":
            debris_spawn_interval = 900   # Faster debris spawn
            hazard_spawn_interval = 1500  # Faster hazard spawn
            base_fuel_depletion = 1.3     # More fuel consumption
            thrust_fuel_depletion = 4.0   # More thrust fuel consumption
            heat_increase_rate = 12.0     # Faster heat increase
            heat_decrease_rate = 4.0      # Slower heat decrease
            player_health = 2             # Less health
        elif self.difficulty == "Cosmic":
            debris_spawn_interval = 800   # Much faster debris spawn
            hazard_spawn_interval = 1000  # Much faster hazard spawn
            base_fuel_depletion = 1.5     # Much more fuel consumption
            thrust_fuel_depletion = 5.0   # Much more thrust fuel consumption
            heat_increase_rate = 15.0     # Much faster heat increase
            heat_decrease_rate = 3.0      # Much slower heat decrease
            player_health = 1             # Only one health
        elif self.difficulty == "DEV":
            debris_spawn_interval = 600   # Very high debris spawn rate
            hazard_spawn_interval = 800   # Very high hazard spawn rate
            base_fuel_depletion = 0.1     # Very low fuel consumption
            thrust_fuel_depletion = 0.2   # Very low thrust fuel consumption
            heat_increase_rate = 1.0      # Very slow heat increase
            heat_decrease_rate = 20.0     # Very fast heat decrease
            player_health = 9999999       # Near infinite health

        # Apply settings to game objects
        self.debris_spawn_interval = debris_spawn_interval
        self.hazard_spawn_interval = hazard_spawn_interval

        # Apply settings to player
        if hasattr(self, 'player') and self.player:
            # Reset tunable stats before applying difficulty/upgrades/skills so
            # repeated recalculations cannot stack bonuses.
            old_max_fuel = max(1, self.player.max_fuel)
            fuel_ratio = max(0.0, min(1.0, self.player.fuel / old_max_fuel))

            self.player.forward_thrust = 0.2
            self.player.reverse_thrust = 0.1
            self.player.rotation_speed = 3
            self.player.max_velocity = 5
            self.player.base_vacuum_range = 20
            self.player.vacuum_range = self.player.base_vacuum_range
            self.player.invincible_duration = 2.0
            self.player.max_fuel = 100.0
            self.player.shoot_cooldown = 0.3
            self.player.max_health = player_health
            self.player.base_fuel_depletion_rate = base_fuel_depletion
            self.player.thrust_fuel_depletion_rate = thrust_fuel_depletion
            self.player.heat_increase_rate = heat_increase_rate
            self.player.heat_decrease_rate = heat_decrease_rate
            # Pass the difficulty to the player
            self.player.difficulty = self.difficulty

            # Set near-infinite ammo in DEV mode
            if self.difficulty == "DEV":
                for ammo_type in self.player.ammo:
                    self.player.ammo[ammo_type] = 9999999  # Near infinite ammo

            # Apply ship upgrades on top of difficulty settings
            self.apply_upgrades()

            # Apply skill effects on top of upgrades
            self.apply_skills()

            if refill_health:
                self.player.health = self.player.max_health
            else:
                self.player.health = max(0, min(self.player.health, self.player.max_health))

            if refill_fuel:
                self.player.fuel = self.player.max_fuel
            else:
                self.player.fuel = max(0.0, min(self.player.max_fuel, self.player.max_fuel * fuel_ratio))

    def apply_upgrades(self):
        """Apply ship upgrades based on upgrade levels"""
        if not hasattr(self, 'player') or not self.player:
            return

        # Apply engine upgrades (speed, thrust, heat management)
        engine_level = self.upgrade_levels["Engines"]
        if engine_level > 0:
            # Improve forward thrust
            self.player.forward_thrust += 0.05 * engine_level
            # Improve reverse thrust
            self.player.reverse_thrust += 0.02 * engine_level
            # Improve max velocity
            self.player.max_velocity += 0.5 * engine_level
            # Improve heat management
            self.player.heat_decrease_rate += 1.0 * engine_level

        # Apply hull upgrades (health, damage resistance)
        hull_level = self.upgrade_levels["Hull"]
        if hull_level > 0:
            # Add bonus health
            self.player.max_health += hull_level
            # Extend invincibility duration after taking damage
            self.player.invincible_duration += 0.2 * hull_level

        # Apply vacuum upgrades (collection range)
        vacuum_level = self.upgrade_levels["Vacuum"]
        if vacuum_level > 0:
            # Increase vacuum range
            self.player.base_vacuum_range += 10 * vacuum_level
            self.player.vacuum_range = self.player.base_vacuum_range

        # Apply weapon upgrades (projectile damage, cooldown)
        weapon_level = self.upgrade_levels["Weapons"]
        if weapon_level > 0:
            # Reduce shoot cooldown
            self.player.shoot_cooldown = max(0.1, 0.3 - 0.03 * weapon_level)
            # Projectile cost remains the same

        # Apply fuel upgrades (capacity, efficiency)
        fuel_level = self.upgrade_levels["Fuel"]
        if fuel_level > 0:
            # Increase max fuel capacity
            old_max = self.player.max_fuel
            self.player.max_fuel += 20.0 * fuel_level
            # Refill to maintain same percentage
            if old_max > 0:
                fuel_percentage = self.player.fuel / old_max
                self.player.fuel = self.player.max_fuel * fuel_percentage
            # Improve fuel efficiency
            self.player.base_fuel_depletion_rate *= (1.0 - 0.1 * min(fuel_level, 5))

    def apply_skills(self):
        """Apply effects of unlocked skills to the player"""
        if not hasattr(self, 'player') or not self.player:
            return

        # Initialize variables to track cumulative effects
        effects = {
            "rotation_speed": 0,
            "max_velocity": 0,
            "forward_thrust": 0,
            "reverse_thrust": 0,
            "invincible_duration": 0,
            "heat_decrease_rate": 0,
            "heat_increase_rate": 0,
            "base_fuel_depletion_rate": 0,
            "max_fuel": 0,
            "health": 0,
            "vacuum_range": 0,
            "credits_multiplier": 0,
            "valuable_debris_chance": 0
        }

        # Collect effects from all unlocked skills
        for skill_id, skill in self.skills.items():
            if skill.unlocked:
                for effect_name, effect_value in skill.effects.items():
                    if effect_name in effects:
                        effects[effect_name] += effect_value

        # Apply collected effects to player

        # Movement effects
        self.player.rotation_speed += effects["rotation_speed"]
        self.player.max_velocity += effects["max_velocity"]
        self.player.forward_thrust += effects["forward_thrust"]
        self.player.reverse_thrust += effects["reverse_thrust"]

        # Defensive effects
        self.player.invincible_duration += effects["invincible_duration"]
        self.player.max_health += effects["health"]

        # Engine effects
        self.player.heat_decrease_rate += effects["heat_decrease_rate"]
        if effects["heat_increase_rate"] < 0:  # Negative value means reduction
            self.player.heat_increase_rate += effects["heat_increase_rate"]  # Add negative value to reduce

        # Fuel effects
        if effects["base_fuel_depletion_rate"] < 0:  # Negative value means reduction
            # Apply as a percentage reduction
            reduction_factor = -effects["base_fuel_depletion_rate"]  # Convert to positive for calculation
            self.player.base_fuel_depletion_rate *= (1.0 - reduction_factor)

        if effects["max_fuel"] > 0:
            old_max = self.player.max_fuel
            self.player.max_fuel += effects["max_fuel"]
            # Refill to maintain same percentage
            if old_max > 0:
                fuel_percentage = self.player.fuel / old_max
                self.player.fuel = self.player.max_fuel * fuel_percentage

        # Collection effects
        self.player.base_vacuum_range += effects["vacuum_range"]
        self.player.vacuum_range = self.player.base_vacuum_range

        # Store credits multiplier for use when collecting debris
        self.credits_multiplier = 1.0 + effects["credits_multiplier"]

        # Store valuable debris chance for use when spawning debris
        self.valuable_debris_chance = effects["valuable_debris_chance"]

    def new_game(self):
        # Reset game state
        self.all_sprites = pygame.sprite.Group()
        self.debris = pygame.sprite.Group()
        self.hazards = pygame.sprite.Group()
        self.power_ups = pygame.sprite.Group()
        self.projectiles = pygame.sprite.Group()
        self.hub_stations = pygame.sprite.Group()
        self.gravity_wells = pygame.sprite.Group()
        self.player = Player()
        self.all_sprites.add(self.player)
        self.level = 1
        self.debris_count = 0
        self.debris_target = 10
        self.contract_streak = 0
        self.current_sector_id = 'open_orbit'
        self.active_sector_event = None
        self.next_sector_event_time = time.time() + 25
        self.assign_next_contract()
        self.xp = 0  # Reset XP when starting a new game
        self.xp_to_next_level = 100  # Reset XP threshold
        self.credits = 0  # Ensure credits are reset for new games
        self.debris_spawn_timer = pygame.time.get_ticks()
        self.hazard_spawn_timer = pygame.time.get_ticks()
        self.power_up_spawn_timer = pygame.time.get_ticks()

        # Reset hub station
        self.hub_station = None

        # Reset junk type counters
        self.junk_collected = {
            'satellite': 0,
            'fuel_tank': 0,
            'space_junk': 0,
            'iron_refinery': 0,
            'meteorite_iron': 0
        }

        # Reset messages
        self.show_level_message = False
        self.show_power_up_message = False
        self.show_combo_message = False

        # Reset game over reason
        self.game_over_reason = None

        # Reset player combo
        self.player.combo_count = 0
        self.player.last_debris_time = 0

        # Ensure player starts with full fuel
        self.player.fuel = self.player.max_fuel

        # Check if there's a save file for the current profile
        profile_path = self.get_profile_path()
        save_file = self.get_save_json_path()
        legacy_save_file = os.path.join(profile_path, 'run_state.txt')

        loaded_existing_run = False

        if (os.path.exists(save_file) or os.path.exists(legacy_save_file)) and self.save_profile_active:
            # Load the saved game state
            if self.load_run_state():
                print(f"Loaded save from profile {self.current_save_profile + 1}")
                loaded_existing_run = True
            else:
                # If loading fails, spawn a new hub station
                self.spawn_hub_station()
        else:
            # No save file, start a new game
            for skill in self.skills.values():
                skill.unlocked = False
            self.spawn_hub_station()

        # Apply difficulty settings
        self.apply_difficulty_settings(refill_health=not loaded_existing_run, refill_fuel=not loaded_existing_run)

        # Load run statistics if they exist
        self.load_run_statistics()

        # Start a new run
        self.run_stats['best_run_level'] = 0
        self.run_stats['best_run_credits'] = 0

    def show_upgrade_shop(self):
        """Show the ship upgrade shop with available upgrades"""
        # Clear existing UI elements
        for element in self.ui_elements['upgrade_shop']:
            element.kill()
        self.ui_elements['upgrade_shop'] = []

        return_state = self.previous_state or GameState.HUB_STATION_MENU
        if return_state == GameState.HUB_STATION_MENU:
            metrics, shop_bg_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
            body_rect = self.get_dashboard_body(shop_bg_rect, content_rect)
            self.create_dashboard_nav(nav_rect, active_label="Upgrades")
        else:
            metrics, shop_bg_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.78, 0.78, header=104, footer=68)
            nav_rect = None
            content_rect = None
        category_spacing = max(58, min(76, (body_rect.height - metrics.small_gap * (len(self.upgrade_categories) - 1)) // len(self.upgrade_categories))) + metrics.small_gap
        start_y = body_rect.top

        # Create back button
        button_width = 200
        button_height = metrics.button_height
        back_button_rect = action_bar(footer_rect, 1, button_width, button_height, metrics.small_gap)[0]
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['upgrade_shop'].append(back_button)

        # Create upgrade buttons for each category
        for i, category in enumerate(self.upgrade_categories):
            y_pos = start_y + i * category_spacing

            # Position button on the right side with more space
            upgrade_button_width = min(210, max(150, body_rect.width // 3))
            button_rect = pygame.Rect(
                body_rect.right - upgrade_button_width - 12,
                y_pos + 4,
                upgrade_button_width,
                button_height
            )

            # Set button text based on current level
            level = self.upgrade_levels[category]
            button_text = f"Upgrade {category}"
            if level > 0:
                button_text += f" (Lvl {level})"

            upgrade_button = pygame_gui.elements.UIButton(
                relative_rect=button_rect,
                text=button_text,
                manager=self.ui_manager
            )
            self.ui_elements['upgrade_shop'].append(upgrade_button)

        running = True
        while running and self.state == GameState.UPGRADE_SHOP:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key explicitly
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.save_upgrades()
                    self.go_back(return_state, "Escape key pressed in shop")
                    if return_state != GameState.HUB_STATION_MENU and hasattr(self.player, 'original_invincible_state'):
                        self.player.invincible = self.player.original_invincible_state
                    running = False
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue
                self.process_ui_events(event)

                # Handle Back button clicks directly
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if len(self.ui_elements['upgrade_shop']) > 0 and event.ui_element == self.ui_elements['upgrade_shop'][0]:
                            self.save_upgrades()
                            self.go_back(return_state, "Back button clicked in shop")
                            if return_state != GameState.HUB_STATION_MENU and hasattr(self.player, 'original_invincible_state'):
                                self.player.invincible = self.player.original_invincible_state
                            running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            self.draw_stars()
            if return_state == GameState.HUB_STATION_MENU:
                self.draw_dashboard_shell(shop_bg_rect, nav_rect, content_rect, "Upgrades", f"Credits {self.credits}", active_label="Upgrades")
            else:
                draw_panel(self.screen, shop_bg_rect.x, shop_bg_rect.y, shop_bg_rect.width, shop_bg_rect.height)
                self.draw_menu_header(shop_bg_rect, header_rect, "Ship Upgrades", f"Credits {self.credits}")

            # Draw upgrade information for each category
            for i, category in enumerate(self.upgrade_categories):
                level = self.upgrade_levels[category]
                y_pos = start_y + i * category_spacing
                row_rect = pygame.Rect(body_rect.left, y_pos - 6, body_rect.width, max(52, category_spacing - metrics.small_gap))
                self.draw_card(row_rect)

                # Calculate text positions - use left side for text
                text_x = row_rect.left + metrics.small_gap

                # Show current level
                self.draw_text_in_rect(f"{category} Level {level}", pygame.Rect(text_x, y_pos, row_rect.width - 240, 24), 22, WHITE, "left", max_lines=1)

                # Show cost if not max level
                if level < len(self.upgrade_costs):
                    cost = self.upgrade_costs[level]
                    cost_color = GREEN if self.credits >= cost else RED
                    self.draw_text_in_rect(f"Cost {cost}", pygame.Rect(text_x, y_pos + 28, 96, 22), 17, cost_color, "left", max_lines=1)

                    # Show detailed benefits of current and next level
                    benefits_y = y_pos + 60

                    # Define benefits for each category and level
                    benefits = {
                        "Engines": {
                            "Forward Thrust": f"+{0.05 * level:.2f} -> +{0.05 * (level+1):.2f}",
                            "Reverse Thrust": f"+{0.02 * level:.2f} -> +{0.02 * (level+1):.2f}",
                            "Max Velocity": f"+{0.5 * level:.1f} -> +{0.5 * (level+1):.1f}",
                            "Heat Management": f"+{1.0 * level:.1f} -> +{1.0 * (level+1):.1f}"
                        },
                        "Hull": {
                            "Health": f"+{level} -> +{level+1}",
                            "Invincibility Duration": f"+{0.2 * level:.1f}s -> +{0.2 * (level+1):.1f}s"
                        },
                        "Vacuum": {
                            "Collection Range": f"+{10 * level} -> +{10 * (level+1)}"
                        },
                        "Weapons": {
                            "Cooldown Reduction": f"{max(0.1, 0.3 - 0.03 * level):.2f}s -> {max(0.1, 0.3 - 0.03 * (level+1)):.2f}s"
                        },
                        "Fuel": {
                            "Max Capacity": f"+{20.0 * level:.1f} -> +{20.0 * (level+1):.1f}",
                            "Efficiency": f"-{min(50, 10 * level)}% -> -{min(50, 10 * (level+1))}%"
                        }
                    }

                    if category in benefits:
                        benefit_text = " | ".join(
                            f"{benefit_name}: {benefit_value}"
                            for benefit_name, benefit_value in benefits[category].items()
                        )
                        self.draw_text_in_rect(
                            benefit_text,
                            pygame.Rect(text_x + 112, y_pos + 28, max(80, row_rect.width - 370), 22),
                            14,
                            LIGHT_BLUE,
                            "left",
                            max_lines=1
                        )
                else:
                    self.draw_text("MAXED OUT", 20, text_x, y_pos + 30, YELLOW, "left")

                    # Show detailed benefits of max level
                    benefits_y = y_pos + 60

                    # Define benefits for each category at max level
                    max_benefits = {
                        "Engines": {
                            "Forward Thrust": f"+{0.05 * level:.2f}",
                            "Reverse Thrust": f"+{0.02 * level:.2f}",
                            "Max Velocity": f"+{0.5 * level:.1f}",
                            "Heat Management": f"+{1.0 * level:.1f}"
                        },
                        "Hull": {
                            "Health": f"+{level}",
                            "Invincibility Duration": f"+{0.2 * level:.1f}s"
                        },
                        "Vacuum": {
                            "Collection Range": f"+{10 * level}"
                        },
                        "Weapons": {
                            "Cooldown Reduction": f"{max(0.1, 0.3 - 0.03 * level):.2f}s"
                        },
                        "Fuel": {
                            "Max Capacity": f"+{20.0 * level:.1f}",
                            "Efficiency": f"-{min(50, 10 * level)}%"
                        }
                    }

                    if category in max_benefits:
                        benefit_text = " | ".join(
                            f"{benefit_name}: {benefit_value}"
                            for benefit_name, benefit_value in max_benefits[category].items()
                        )
                        self.draw_text_in_rect(
                            benefit_text,
                            pygame.Rect(text_x + 112, y_pos + 28, max(80, row_rect.width - 370), 22),
                            14,
                            LIGHT_BLUE,
                            "left",
                            max_lines=1
                        )

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_skill_tree(self):
        """Show the skill tree with available skills to unlock using XP"""
        # Clear existing UI elements
        for element in self.ui_elements['skill_tree']:
            element.kill()
        self.ui_elements['skill_tree'] = []

        metrics, shell_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.92, height_ratio=0.86)
        tree_bg_rect = self.get_dashboard_body(shell_rect, content_rect)
        self.create_dashboard_nav(nav_rect, active_label="Skills")

        # Create back button
        button_width = 200
        button_height = metrics.button_height
        back_button_rect = action_bar(footer_rect, 1, button_width, button_height, metrics.small_gap)[0]
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['skill_tree'].append(back_button)

        # Create skill buttons for each skill
        skill_button_width, skill_button_height, skill_button_gap = self.skill_tree_button_size(tree_bg_rect)
        skill_rects = self.skill_tree_node_rects(
            tree_bg_rect,
            skill_button_width,
            skill_button_height,
            skill_button_gap,
        )

        for skill_id, skill in self.skills.items():
            button_rect = skill_rects[skill_id]

            # Set button text based on whether skill is unlocked
            button_text = skill.name
            if skill.unlocked:
                button_text += " (Unlocked)"

            skill_button = pygame_gui.elements.UIButton(
                relative_rect=button_rect,
                text=button_text,
                manager=self.ui_manager
            )

            # Disable button if skill is already unlocked or prerequisites aren't met
            if skill.unlocked:
                skill_button.disable()
            else:
                # Check if prerequisites are met
                prereqs_met = True
                for prereq_id in skill.prerequisites:
                    if prereq_id in self.skills and not self.skills[prereq_id].unlocked:
                        prereqs_met = False
                        break

                if not prereqs_met:
                    skill_button.disable()

            self.ui_elements['skill_tree'].append(skill_button)

        # Skill tree loop
        running = True
        return_state = self.previous_state or GameState.HUB_STATION_MENU
        while running and self.state == GameState.SKILL_TREE:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key explicitly
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.save_skills()
                    self.go_back(return_state, "Escape key pressed in skill tree")
                    if return_state != GameState.HUB_STATION_MENU and hasattr(self.player, 'original_invincible_state'):
                        self.player.invincible = self.player.original_invincible_state
                    running = False
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue

                # Handle button clicks
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if event.ui_element == back_button:  # Back button
                            self.save_skills()
                            self.go_back(return_state, "Back button clicked in skill tree")
                            if return_state != GameState.HUB_STATION_MENU and hasattr(self.player, 'original_invincible_state'):
                                self.player.invincible = self.player.original_invincible_state
                            running = False
                        else:
                            # Handle skill button clicks
                            button_index = self.ui_elements['skill_tree'].index(event.ui_element)
                            if button_index > 0:  # Skip back button (index 0)
                                skill_index = button_index - 1
                                skill_id = list(self.skills.keys())[skill_index]
                                skill = self.skills[skill_id]

                                # Check if player has enough XP
                                if self.xp >= skill.xp_cost:
                                    # Unlock the skill
                                    skill.unlocked = True
                                    # Deduct XP
                                    self.xp -= skill.xp_cost
                                    # Update button text
                                    event.ui_element.set_text(f"{skill.name} (Unlocked)")
                                    event.ui_element.disable()
                                    # Recalculate all derived ship stats so skill effects do not stack.
                                    self.apply_difficulty_settings()
                                    # Save skills
                                    self.save_skills()

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            self.draw_stars()  # Draw starry background
            self.draw_dashboard_shell(shell_rect, nav_rect, content_rect, "Skills", f"Available XP {int(self.xp)}", active_label="Skills")
            self.draw_card(tree_bg_rect)

            # Draw skill tree connections (lines between skills)
            for skill_id, skill in self.skills.items():
                skill_x, skill_y = skill_rects[skill_id].center

                # Draw lines to prerequisites
                for prereq_id in skill.prerequisites:
                    if prereq_id in self.skills:
                        prereq = self.skills[prereq_id]
                        prereq_x, prereq_y = skill_rects[prereq_id].center

                        # Determine line color based on unlock status
                        if skill.unlocked and prereq.unlocked:
                            line_color = GREEN  # Both skills unlocked
                        elif prereq.unlocked:
                            line_color = YELLOW  # Prerequisite unlocked, skill locked
                        else:
                            line_color = PALETTE.border  # Both skills locked

                        # Draw line
                        pygame.draw.line(self.screen, line_color, (skill_x, skill_y), (prereq_x, prereq_y), 2)

            # Draw skill information when hovering over a skill
            mouse_pos = pygame.mouse.get_pos()
            for i, skill_id in enumerate(self.skills):
                skill = self.skills[skill_id]
                button_rect = skill_rects[skill_id]

                if button_rect.collidepoint(mouse_pos):
                    # Draw skill info panel
                    info_width = 300
                    info_height = 200
                    info_x = max(10, min(SCREEN_WIDTH - info_width - 10, mouse_pos[0]))
                    info_y = max(10, min(SCREEN_HEIGHT - info_height - 10, mouse_pos[1]))

                    info_rect = pygame.Rect(info_x, info_y, info_width, info_height)
                    self.draw_card(info_rect, active=True)

                    # Draw skill name
                    self.draw_text(skill.name, 24, info_rect.centerx, info_rect.top + 20, YELLOW)

                    # Draw skill description
                    self.draw_multiline_text(
                        [skill.description],
                        18,
                        info_rect.centerx,
                        info_rect.top + 50,
                        WHITE,
                        max_width=info_width - 20
                    )

                    # Draw skill effects
                    effects_text = []
                    for effect_name, effect_value in skill.effects.items():
                        # Format effect name for display
                        display_name = effect_name.replace("_", " ").title()

                        # Format effect value
                        if effect_name in ["base_fuel_depletion_rate", "heat_increase_rate"] and effect_value < 0:
                            # For reduction effects, show as percentage
                            effects_text.append(f"{display_name}: -{-effect_value * 100:.0f}%")
                        elif effect_name == "score_multiplier" or effect_name == "valuable_debris_chance":
                            # For multiplier effects, show as percentage
                            effects_text.append(f"{display_name}: +{effect_value * 100:.0f}%")
                        else:
                            # For other effects, show as value
                            effects_text.append(f"{display_name}: +{effect_value}")

                    self.draw_multiline_text(
                        effects_text,
                        16,
                        info_rect.centerx,
                        info_rect.top + 100,
                        GREEN,
                        max_width=info_width - 20
                    )

                    # Draw XP cost
                    cost_color = GREEN if self.xp >= skill.xp_cost else RED
                    self.draw_text(f"Cost: {skill.xp_cost} XP", 20, info_rect.centerx, info_rect.bottom - 30, cost_color)

                    # Draw unlock status
                    if skill.unlocked:
                        self.draw_text("UNLOCKED", 20, info_rect.centerx, info_rect.bottom - 10, GREEN)
                    else:
                        # Check if prerequisites are met
                        prereqs_met = True
                        for prereq_id in skill.prerequisites:
                            if prereq_id in self.skills and not self.skills[prereq_id].unlocked:
                                prereqs_met = False
                                break

                        if not prereqs_met:
                            self.draw_text("PREREQUISITES NOT MET", 18, info_rect.centerx, info_rect.bottom - 10, YELLOW)
                        elif self.xp < skill.xp_cost:
                            self.draw_text("NOT ENOUGH XP", 20, info_rect.centerx, info_rect.bottom - 10, RED)
                        else:
                            self.draw_text("AVAILABLE", 20, info_rect.centerx, info_rect.bottom - 10, GREEN)

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def handle_escape_key(self, event):
        """Handle escape key press for menu navigation and global window resizing

        Args:
            event (pygame.event.Event): The event to process

        Returns:
            bool: True if escape was pressed and handled, False otherwise
        """
        if event.type == pygame.VIDEORESIZE:
            self.change_resolution(event.w, event.h)
            return False

        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            # Don't do anything if we're in the main menu
            if self.state == GameState.MAIN_MENU:
                return False

            self.go_back(GameState.MAIN_MENU, "Escape key pressed")
            return True

        return False

    def _log_state_change(self, new_state, reason=None):
        if not hasattr(self, 'state') or self.state == new_state:
            return
        context = f"| Reason: {reason}" if reason else ""
        logging.getLogger('cosmic.system').info(
            f"STATE_CHANGE | From: {self.state.name} | To: {new_state.name} {context}"
        )

    def _sync_previous_state(self):
        stack = getattr(self, 'navigation_stack', [])
        self.previous_state = stack[-1] if stack else None

    def _apply_state(self, new_state, reason=None):
        self._log_state_change(new_state, reason)
        if hasattr(self, 'state') and self.state != new_state and new_state == GameState.HUB_STATION_MENU:
            self.fluctuate_market()
        self.state = new_state
        self._sync_previous_state()

    def clear_navigation(self):
        """Clear screen history when entering an intentional root flow."""
        self.navigation_stack = []
        self.previous_state = None

    def push_state(self, new_state, reason=None):
        """Navigate forward and remember the current screen as the Back target."""
        if hasattr(self, 'state') and self.state != new_state:
            if self.state not in [GameState.GAME_OVER]:
                self.navigation_stack.append(self.state)
        self._apply_state(new_state, reason)

    def replace_state(self, new_state, reason=None):
        """Switch screens without adding a Back entry."""
        self._apply_state(new_state, reason)

    def go_back(self, default_state=GameState.MAIN_MENU, reason=None):
        """Return to the previous meaningful screen, falling back to default_state."""
        target = self.navigation_stack.pop() if getattr(self, 'navigation_stack', []) else default_state
        self._apply_state(target, reason)

    def set_state(self, new_state, reason=None):
        """Replace the game state and log the transition.

        Args:
            new_state (GameState): The new game state
            reason (str, optional): Reason for the state change
        """
        self.replace_state(new_state, reason)

    def run(self):
        previous_state = None
        while True:
            if hasattr(self, '_restore_state') and self.state is None:
                self.state = self._restore_state
                delattr(self, '_restore_state')
                
            # If state has changed, clear all UI elements to prevent overlapping
            if previous_state != self.state:
                # Clear all UI elements from the UI manager
                self.ui_manager.clear_and_reset()

                # Also clear our tracked UI elements
                for menu in self.ui_elements:
                    for element in self.ui_elements[menu]:
                        element.kill()
                    self.ui_elements[menu] = []

                previous_state = self.state

            if self.state == GameState.MAIN_MENU:
                self.show_main_menu()
            elif self.state == GameState.OPTIONS:
                self.show_options_menu()
            elif self.state == GameState.TUTORIAL:
                self.show_tutorial()
            elif self.state == GameState.GAME_OVER:
                self.show_game_over()
            elif self.state == GameState.UPGRADE_SHOP:
                self.show_upgrade_shop()
            elif self.state == GameState.SKILL_TREE:
                self.show_skill_tree()
            elif self.state == GameState.PROFILE_SELECT:
                self.show_profile_select()
            elif self.state == GameState.HUB_STATION_MENU:
                self.show_hub_station_menu()
            elif self.state == GameState.INVENTORY:
                self.show_inventory()
            elif self.state == GameState.SELL_INVENTORY:
                self.show_sell_inventory_menu()
            elif self.state == GameState.PLAYING:
                self.playing()
            elif self.state == GameState.CRAFTING:
                self.show_crafting_menu()

    def show_crafting_menu(self):
        """Show the crafting menu with recipes and components"""
        # Clear existing UI elements
        if 'crafting_menu' not in self.ui_elements:
            self.ui_elements['crafting_menu'] = []

        for element in self.ui_elements['crafting_menu']:
            element.kill()
        self.ui_elements['crafting_menu'] = []

        # Define recipes if not already defined
        if not hasattr(self, 'crafting_recipes'):
            self.crafting_recipes = {
                'basic_ammo_10': {
                    'name': 'Basic Ammo (10)',
                    'components': {'metal_scraps': 5},
                    'output': {'type': 'ammo', 'ammo_type': 'basic', 'quantity': 10}
                },
                'explosive_ammo_5': {
                    'name': 'Explosive Ammo (5)',
                    'components': {'metal_scraps': 5, 'energy_cells': 3},
                    'output': {'type': 'ammo', 'ammo_type': 'explosive', 'quantity': 5}
                },
                'piercing_ammo_5': {
                    'name': 'Piercing Ammo (5)',
                    'components': {'metal_scraps': 8, 'rare_elements': 2},
                    'output': {'type': 'ammo', 'ammo_type': 'piercing', 'quantity': 5}
                },
                'repair_kit': {
                    'name': 'Repair Kit',
                    'components': {'metal_scraps': 10, 'polymer_fragments': 5},
                    'output': {'type': 'consumable', 'effect': 'repair', 'quantity': 1}
                }
            }

        metrics, menu_bg_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
        content_body = self.get_dashboard_body(menu_bg_rect, content_rect)
        self.create_dashboard_nav(nav_rect, active_label="Crafting")

        # Create back button
        button_width = 200
        button_height = metrics.button_height
        back_button_rect = action_bar(footer_rect, 1, button_width, button_height, metrics.small_gap)[0]
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['crafting_menu'].append(back_button)

        # Create recipe buttons
        recipe_buttons = []
        component_area_height = min(112, max(76, content_body.height // 4))
        recipe_area = pygame.Rect(content_body.left, content_body.top + component_area_height + metrics.gap, content_body.width, max(0, content_body.height - component_area_height - metrics.gap))
        recipe_spacing = max(84, min(112, (recipe_area.height - metrics.small_gap * (len(self.crafting_recipes) - 1)) // max(1, len(self.crafting_recipes))))

        for i, (recipe_id, recipe) in enumerate(self.crafting_recipes.items()):
            # Create recipe panel
            recipe_panel_rect = pygame.Rect(
                recipe_area.left,
                recipe_area.top + i * (recipe_spacing + metrics.small_gap),
                recipe_area.width,
                recipe_spacing
            )

            # Create craft button for this recipe
            craft_width = min(120, max(90, recipe_panel_rect.width // 5))
            craft_button_rect = pygame.Rect(
                recipe_panel_rect.right - craft_width - 14,
                recipe_panel_rect.centery - button_height // 2,
                craft_width,
                button_height
            )
            craft_button = pygame_gui.elements.UIButton(
                relative_rect=craft_button_rect,
                text="Craft",
                manager=self.ui_manager,
                object_id=f"craft_button_{recipe_id}"
            )
            recipe_buttons.append((recipe_id, craft_button))
            self.ui_elements['crafting_menu'].append(craft_button)

        # Crafting menu loop
        running = True
        return_state = self.previous_state or GameState.HUB_STATION_MENU
        while running and self.state == GameState.CRAFTING:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key explicitly
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.go_back(return_state, "Escape key pressed in crafting")
                    running = False
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue

                # Handle button clicks
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if event.ui_element == back_button:
                            self.go_back(return_state, "Back from crafting")
                            running = False

                        # Check for craft buttons
                        for recipe_id, button in recipe_buttons:
                            if event.ui_element == button:
                                self.craft_item(recipe_id)

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw crafting menu
            self.draw_stars()
            self.draw_dashboard_shell(menu_bg_rect, nav_rect, content_rect, "Crafting", "Convert salvage into ammunition and consumables.", active_label="Crafting")

            # Draw component counts
            component_rect = pygame.Rect(content_body.left, content_body.top, content_body.width, component_area_height)
            self.draw_card(component_rect)
            self.draw_text_in_rect("Available Components", pygame.Rect(component_rect.left + 14, component_rect.top + 10, component_rect.width - 28, 22), 20, UI_TITLE_COLOR, align="left", max_lines=1)
            component_cards = grid_rects(pygame.Rect(component_rect.left + 14, component_rect.top + 42, max(0, component_rect.width - 28), max(0, component_rect.height - 52)), len(self.player.components), min(4, max(1, len(self.player.components))), metrics.small_gap, aspect=2.8)
            for rect, (component, amount) in zip(component_cards, self.player.components.items()):
                draw_box(self.screen, rect, fill=(15, 18, 25, 178), border=PALETTE.border_soft, radius=6)
                self.draw_text_in_rect(component.replace("_", " ").title(), rect.inflate(-12, -8), 14, UI_MUTED_COLOR, align="left", max_lines=1)
                self.draw_text_in_rect(str(amount), rect.inflate(-12, -8), 18, UI_TEXT_COLOR, align="right", max_lines=1)

            # Draw recipes
            for i, (recipe_id, recipe) in enumerate(self.crafting_recipes.items()):
                # Draw recipe panel background
                recipe_panel_rect = pygame.Rect(
                    recipe_area.left,
                    recipe_area.top + i * (recipe_spacing + metrics.small_gap),
                    recipe_area.width,
                    recipe_spacing
                )
                self.draw_card(recipe_panel_rect)

                # Check if player has enough components
                can_craft = True
                for component, amount in recipe['components'].items():
                    if self.player.components[component] < amount:
                        can_craft = False
                        break

                title_color = UI_TITLE_COLOR if can_craft else UI_MUTED_COLOR
                self.draw_text_in_rect(recipe['name'], pygame.Rect(recipe_panel_rect.left + 14, recipe_panel_rect.top + 12, recipe_panel_rect.width - 160, 24), 22, title_color, "left", max_lines=1)
                component_text = "Requires: " + ", ".join([f"{amount} {comp.replace('_', ' ')}" for comp, amount in recipe['components'].items()])
                self.draw_text_in_rect(component_text, pygame.Rect(recipe_panel_rect.left + 14, recipe_panel_rect.top + 42, recipe_panel_rect.width - 160, 24), 16, UI_MUTED_COLOR, "left", max_lines=1)

                for r_id, button in recipe_buttons:
                    if r_id == recipe_id:
                        if can_craft:
                            button.enable()
                        else:
                            button.disable()

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def craft_item(self, recipe_id):
        """Craft an item from components"""
        if recipe_id not in self.crafting_recipes:
            return False

        recipe = self.crafting_recipes[recipe_id]

        # Check if player has enough components
        for component, amount in recipe['components'].items():
            if self.player.components[component] < amount:
                # Show message that player doesn't have enough components
                self.show_power_up_message = True
                self.power_up_message = f"Not enough {component}!"
                self.power_up_message_time = time.time()
                return False

        # Consume components
        for component, amount in recipe['components'].items():
            self.player.components[component] -= amount

        # Add crafted item
        output = recipe['output']
        if output['type'] == 'ammo':
            # Add ammo
            self.player.ammo[output['ammo_type']] += output['quantity']
        elif output['type'] == 'consumable':
            # Add consumable to inventory
            self.player.inventory.add_item(output['effect'], output['quantity'])

        # Show success message
        self.show_power_up_message = True
        self.power_up_message = f"Crafted: {recipe['name']}!"
        self.power_up_message_time = time.time()

        return True

    def salvage_item(self, slot_index, quantity=1):
        """Break down an item into its component parts"""
        slot = self.player.inventory.slots[slot_index]
        if not slot:
            return {}

        item_type = slot['type']
        quantity = min(quantity, slot['quantity'])
        if quantity <= 0:
            return {}

        # Find the components for this item type
        components_gained = {}
        for debris_type in Debris.DEBRIS_TYPES:
            if debris_type['name'] == item_type:
                # Calculate components based on quantity and randomness
                for component, base_amount in debris_type['components'].items():
                    # Add some randomness to component yield
                    total_amount = 0
                    for _ in range(quantity):
                        # For rare components with fractional values, use probability
                        if base_amount < 1:
                            if random.random() < base_amount:
                                total_amount += 1
                        else:
                            # For normal components, add with slight randomness
                            amount = base_amount + random.randint(-1, 1)
                            total_amount += max(0, amount)

                    if total_amount > 0:
                        components_gained[component] = total_amount
                break

        # Add components to player's component inventory
        for component, amount in components_gained.items():
            self.player.components[component] += amount

        # Remove the original item
        self.player.inventory.remove_item(slot_index, quantity)

        # Show message about components gained
        if components_gained:
            components_text = ", ".join([f"{amount} {comp}" for comp, amount in components_gained.items()])
            self.show_power_up_message = True
            self.power_up_message = f"Salvaged: {components_text}"
            self.power_up_message_time = time.time()

        return components_gained

    def sell_item(self, slot_index, quantity=1):
        """Sell a specific quantity of items from an inventory slot"""
        slot = self.player.inventory.slots[slot_index]
        if not slot:
            return 0

        item_type = slot['type']
        quantity = min(quantity, slot['quantity'])
        if quantity <= 0:
            return 0

        # Calculate unit value with market multipliers
        item_value = 0
        for debris_type in Debris.DEBRIS_TYPES:
            if debris_type['name'] == item_type:
                multiplier = self.market_multipliers.get(item_type, 1.0)
                item_value = int(debris_type['value'] * multiplier)
                break

        total_credits = item_value * quantity
        self.credits += total_credits

        # Deduct quantity from slot
        self.player.inventory.remove_item(slot_index, quantity)

        # Show notification message
        self.show_power_up_message = True
        display_name = item_type.replace('_', ' ').title()
        self.power_up_message = f"Sold {quantity}x {display_name} for {total_credits} credits!"
        self.power_up_message_time = time.time()

        return total_credits

    def use_inventory_item(self, slot_index):
        """Use a consumable item from the inventory."""
        slot = self.player.inventory.slots[slot_index]
        if not slot:
            return False

        item_type = slot['type']
        if item_type == 'repair':
            if self.player.health >= self.player.max_health:
                self.show_power_up_message = True
                self.power_up_message = "Hull is already fully repaired!"
                self.power_up_message_time = time.time()
                return False

            self.player.health = min(self.player.max_health, self.player.health + 1)
            self.player.inventory.remove_item(slot_index, 1)
            self.show_power_up_message = True
            self.power_up_message = "Repair kit used: +1 hull"
            self.power_up_message_time = time.time()
            return True

        self.show_power_up_message = True
        self.power_up_message = f"{item_type.replace('_', ' ').title()} cannot be used directly."
        self.power_up_message_time = time.time()
        return False

    def show_inventory(self):
        """Show the player's inventory and ship information"""
        # Clear existing UI elements
        for element in self.ui_elements['inventory']:
            element.kill()
        self.ui_elements['inventory'] = []

        metrics, inventory_bg_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
        content_body = self.get_dashboard_body(inventory_bg_rect, content_rect)
        self.create_dashboard_nav(nav_rect, active_label=None)

        # Create back button
        button_width = 200
        button_height = metrics.button_height
        action_rects = action_bar(footer_rect, 3, button_width, button_height, metrics.small_gap)
        craft_button_rect, salvage_all_button_rect, back_button_rect = action_rects
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['inventory'].append(back_button)

        # Create "Salvage All" button
        salvage_all_button = pygame_gui.elements.UIButton(
            relative_rect=salvage_all_button_rect,
            text="Salvage All",
            manager=self.ui_manager
        )
        self.ui_elements['inventory'].append(salvage_all_button)

        # Create "Craft" button to go to crafting menu
        craft_button = pygame_gui.elements.UIButton(
            relative_rect=craft_button_rect,
            text="Craft",
            manager=self.ui_manager
        )
        self.ui_elements['inventory'].append(craft_button)

        slot_area_width = min(content_body.width, max(360, int(content_body.width * 0.66)))
        slot_area = pygame.Rect(content_body.left, content_body.top, slot_area_width, min(content_body.height, max(260, int(content_body.height * 0.62))))
        summary_area = pygame.Rect(slot_area.right + metrics.gap, content_body.top, content_body.right - slot_area.right - metrics.gap, slot_area.height)
        if summary_area.width < 180:
            slot_area = pygame.Rect(content_body.left, content_body.top, content_body.width, min(content_body.height, max(260, int(content_body.height * 0.62))))
            summary_area = pygame.Rect(content_body.left, slot_area.bottom + metrics.gap, content_body.width, content_body.bottom - slot_area.bottom - metrics.gap)
        slot_cells = grid_rects(slot_area, 8, 4, metrics.small_gap, aspect=0.88)
        slot_size = max(46, min(74, min(cell.width for cell in slot_cells) - 12 if slot_cells else 64))
        slots_per_row = 4

        salvage_buttons = []
        use_buttons = []
        for i in range(8):
            cell = slot_cells[i]
            x = cell.centerx - slot_size // 2
            y = cell.top + 8
            salvage_button = pygame_gui.elements.UIButton(
                relative_rect=pygame.Rect(cell.left + 8, y + slot_size + 6, cell.width - 16, 24),
                text="Salvage",
                manager=self.ui_manager,
                object_id=f"salvage_button_{i}"
            )
            salvage_buttons.append(salvage_button)
            self.ui_elements['inventory'].append(salvage_button)
            use_button = pygame_gui.elements.UIButton(
                relative_rect=pygame.Rect(cell.left + 8, y + slot_size + 34, cell.width - 16, 24),
                text="Use",
                manager=self.ui_manager,
                object_id=f"use_button_{i}"
            )
            use_buttons.append(use_button)
            self.ui_elements['inventory'].append(use_button)

        # Inventory loop
        running = True
        while running and self.state == GameState.INVENTORY:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key explicitly
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.go_back(GameState.PLAYING, "Escape key pressed in inventory")
                    running = False
                    continue

                # Check for Tab key to close inventory
                if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
                    self.go_back(GameState.PLAYING, "Tab key pressed")
                    running = False

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue

                # Handle button clicks
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if event.ui_element == back_button:
                            self.go_back(GameState.PLAYING, "Back button clicked")
                            running = False
                        elif event.ui_element == salvage_all_button:
                            # Salvage all items in inventory
                            for i in range(len(self.player.inventory.slots)):
                                if self.player.inventory.slots[i]:
                                    self.salvage_item(i, quantity=self.player.inventory.slots[i]['quantity'])
                        elif event.ui_element == craft_button:
                            # Go to crafting menu
                            self.push_state(GameState.CRAFTING, "Going to crafting menu")
                            running = False
                        # Check for salvage buttons
                        for i, button in enumerate(salvage_buttons):
                            if event.ui_element == button and self.player.inventory.slots[i]:
                                keys = pygame.key.get_pressed()
                                if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
                                    qty = self.player.inventory.slots[i]['quantity']
                                else:
                                    qty = 1
                                self.salvage_item(i, quantity=qty)
                        for i, button in enumerate(use_buttons):
                            if event.ui_element == button and self.player.inventory.slots[i]:
                                self.use_inventory_item(i)

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw inventory screen
            self.draw_stars()
            self.draw_dashboard_shell(inventory_bg_rect, nav_rect, content_rect, "Inventory", "Cargo, components, ammunition, and ship readiness.", active_label="Station")

            # Draw inventory slots
            for i in range(8):
                cell = slot_cells[i]
                self.draw_card(cell)
                x = cell.centerx - slot_size // 2
                y = cell.top + 8

                # Draw slot background
                slot_rect = pygame.Rect(x, y, slot_size, slot_size)
                draw_box(self.screen, slot_rect, fill=(14, 17, 24, 210), border=PALETTE.border_soft, radius=6)

                # Draw item if slot is not empty
                slot_data = self.player.inventory.slots[i]
                if slot_data:
                    item_type = slot_data['type']
                    is_consumable = item_type == 'repair'
                    if is_consumable:
                        salvage_buttons[i].disable()
                        use_buttons[i].enable()
                    else:
                        salvage_buttons[i].enable()
                        use_buttons[i].disable()
                    # Draw item icon based on type
                    quantity = slot_data['quantity']

                    # Find the debris type to get the image
                    for debris_type in Debris.DEBRIS_TYPES:
                        if debris_type['name'] == item_type:
                            # Draw a scaled version of the debris image
                            item_image = load_image(debris_type['image'], scale=0.04)
                            item_rect = item_image.get_rect(center=(x + slot_size//2, y + slot_size//2 - 10))
                            self.screen.blit(item_image, item_rect)
                            break
                    if item_type == 'repair':
                        pygame.draw.circle(self.screen, GREEN, (x + slot_size//2, y + slot_size//2 - 10), 18, 3)
                        self.draw_text("+", 28, x + slot_size//2, y + slot_size//2 - 12, GREEN)

                    # Draw quantity
                    self.draw_text(str(quantity), 16, x + slot_size//2, y + slot_size - 15, WHITE)

                else:
                    salvage_buttons[i].disable()
                    use_buttons[i].disable()

            self.draw_text_in_rect("Shift-click Salvage to process a full stack.", pygame.Rect(slot_area.left, slot_area.bottom + 6, slot_area.width, 24), 14, UI_MUTED_COLOR, align="left", max_lines=1)

            if summary_area.height > 0:
                self.draw_card(summary_area)
                self.draw_text_in_rect("Resources", pygame.Rect(summary_area.left + 14, summary_area.top + 12, summary_area.width - 28, 24), 20, UI_TITLE_COLOR, align="left", max_lines=1)
                current_y = summary_area.top + 46
                rows = list(self.player.components.items()) + list(self.player.ammo.items())
                for label, amount in rows[:8]:
                    row_rect = pygame.Rect(summary_area.left + 14, current_y, summary_area.width - 28, 22)
                    self.draw_text_in_rect(label.replace("_", " ").title(), row_rect, 15, UI_MUTED_COLOR, align="left", max_lines=1)
                    self.draw_text_in_rect(str(amount), row_rect, 16, UI_TEXT_COLOR, align="right", max_lines=1)
                    current_y += 24

            ship_rect = pygame.Rect(content_body.left, max(slot_area.bottom + 36, summary_area.bottom + metrics.gap if summary_area.height > 0 else slot_area.bottom + 36), content_body.width, content_body.bottom - max(slot_area.bottom + 36, summary_area.bottom + metrics.gap if summary_area.height > 0 else slot_area.bottom + 36))
            if ship_rect.height > 46:
                self.draw_card(ship_rect)
                self.draw_text_in_rect("Ship Upgrades", pygame.Rect(ship_rect.left + 14, ship_rect.top + 10, ship_rect.width - 28, 22), 19, UI_TITLE_COLOR, align="left", max_lines=1)
                upgrade_cards = grid_rects(pygame.Rect(ship_rect.left + 14, ship_rect.top + 40, max(0, ship_rect.width - 28), max(0, ship_rect.height - 50)), len(self.upgrade_categories), min(5, len(self.upgrade_categories)), metrics.small_gap, aspect=2.2)
                for rect, category in zip(upgrade_cards, self.upgrade_categories):
                    draw_box(self.screen, rect, fill=(15, 18, 25, 178), border=PALETTE.border_soft, radius=6)
                    self.draw_text_in_rect(category, rect.inflate(-10, -6), 14, UI_MUTED_COLOR, align="left", max_lines=1)
                    self.draw_text_in_rect(f"Lv {self.upgrade_levels[category]}", rect.inflate(-10, -6), 16, UI_TEXT_COLOR, align="right", max_lines=1)


            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_hub_station_menu(self):
        """Show the hub station menu with options to upgrade, save & quit, or continue"""
        self.refresh_contract_board()
        metrics, menu_bg_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
        
        def setup_ui():
            self.create_dashboard_nav(nav_rect, active_label="Station")
            for element in self.ui_elements.get('hub_station_actions', []):
                element.kill()
            self.ui_elements['hub_station_actions'] = []
            button_width = 200
            button_height = metrics.button_height
            action_rects = action_bar(footer_rect, 2, button_width, button_height, metrics.small_gap)
            save_quit_button = pygame_gui.elements.UIButton(relative_rect=action_rects[0], text="Save & Quit", manager=self.ui_manager)
            continue_button = pygame_gui.elements.UIButton(relative_rect=action_rects[1], text="Continue", manager=self.ui_manager)
            self.ui_elements['hub_station_actions'].extend([save_quit_button, continue_button])
            
        setup_ui()

        # Hub station menu loop
        running = True
        if getattr(self, 'dashboard_open_contract_board', False):
            self.dashboard_open_contract_board = False
            self.show_contract_board()
            setup_ui()
            
        while running and self.state == GameState.HUB_STATION_MENU:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key for menu navigation
                if self.handle_escape_key(event):
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue

                # Handle button clicks
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if event.ui_element in self.ui_elements.get('hub_station_actions', []):
                            index = self.ui_elements['hub_station_actions'].index(event.ui_element)
                            if index == 0:  # Save & Quit
                                # Save is already done when entering the hub station menu
                                self.clear_navigation()
                                self.replace_state(GameState.MAIN_MENU, "Save & Quit button clicked")
                                # Restore player's original invincibility state
                                if hasattr(self.player, 'original_invincible_state'):
                                    self.player.invincible = self.player.original_invincible_state
                                running = False
                            elif index == 1:  # Continue
                                self.go_back(GameState.PLAYING, "Continue button clicked")
                                # Restore player's original invincibility state
                                if hasattr(self.player, 'original_invincible_state'):
                                    self.player.invincible = self.player.original_invincible_state
                                running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            self.draw_stars()
            contract = getattr(self, 'active_contract', None)
            subtitle = "Choose a station service"
            if contract:
                subtitle = f"{self.get_current_sector()['name']} | {contract['title']} {contract['progress']}/{contract['target']}"
            content_body = self.draw_dashboard_shell(menu_bg_rect, nav_rect, content_rect, "Station Services", subtitle, active_label="Station")

            summary_cards = grid_rects(pygame.Rect(content_body.left, content_body.top, content_body.width, min(150, content_body.height)), 3, 3, metrics.small_gap, aspect=2.4)
            summary = [
                ("Credits", str(self.credits), PALETTE.credit),
                ("XP", f"{int(self.xp)}/{int(self.xp_to_next_level)}", PALETTE.xp),
                ("Sector", self.get_current_sector()['name'], PALETTE.accent),
            ]
            for rect, (label, value, color) in zip(summary_cards, summary):
                self.draw_card(rect)
                self.draw_text_in_rect(label, pygame.Rect(rect.left + 14, rect.top + 10, rect.width - 28, 20), 15, UI_MUTED_COLOR, align="left", max_lines=1)
                self.draw_text_in_rect(value, pygame.Rect(rect.left + 14, rect.top + 34, max(0, rect.width - 28), max(0, rect.height - 42)), 23, color, align="left", max_lines=1)

            body_y = content_body.top + min(170, max(92, content_body.height // 3))
            body_text = [
                "Progress is saved at this station.",
                "Use the left rail to upgrade, craft, sell cargo, or choose your next contract.",
                "Continue returns directly to the current run.",
            ]
            self.draw_multiline_text(body_text, 18, content_body.left, body_y, UI_TEXT_COLOR, align="left", line_spacing=1.35, max_width=content_body.width)

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_contract_board(self):
        """Let the player choose the next active contract at the station."""
        for element in self.ui_elements['hub_station_menu']:
            element.kill()
        self.ui_elements['hub_station_menu'] = []
        self.refresh_contract_board()

        metrics, panel_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
        content_body = self.get_dashboard_body(panel_rect, content_rect)
        self.create_dashboard_nav(nav_rect, active_label="Contracts")
        contract_buttons = []
        button_height = metrics.button_height
        contract_button_width = min(190, max(140, content_body.width // 3))
        cards = vertical_stack(content_body, len(self.available_contracts), max(84, button_height + 34), metrics.small_gap, max_width=content_body.width, align="left")
        for index, contract in enumerate(self.available_contracts):
            button_rect = pygame.Rect(cards[index].right - contract_button_width - 14, cards[index].top + 12, contract_button_width, button_height)
            label = f"{contract['title']} - {contract['target']} target"
            button = pygame_gui.elements.UIButton(relative_rect=button_rect, text=label, manager=self.ui_manager)
            contract_buttons.append(button)
            self.ui_elements['hub_station_menu'].append(button)

        back_rect = action_bar(footer_rect, 1, 180, button_height, metrics.small_gap)[0]
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_rect,
            text="Back",
            manager=self.ui_manager,
        )
        self.ui_elements['hub_station_menu'].append(back_button)

        choosing = True
        while choosing and self.state == GameState.HUB_STATION_MENU:
            time_delta = self.clock.tick(FPS) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    choosing = False
                    continue
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    choosing = False
                    continue
                if event.type == pygame.USEREVENT and event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                    if event.ui_element == back_button:
                        choosing = False
                    elif event.ui_element in contract_buttons:
                        self.choose_contract(contract_buttons.index(event.ui_element))
                        self.write_save_json()
                        choosing = False

            self.ui_manager.update(time_delta)
            self.draw_stars()
            visible_body = self.draw_dashboard_shell(panel_rect, nav_rect, content_rect, "Contract Board", self.get_current_sector()['summary'], active_label="Contracts")
            for index, contract in enumerate(self.available_contracts):
                card = cards[index]
                self.draw_card(card)
                detail = f"+{contract['xp']} XP  +{contract['credits']} cr"
                if contract.get('item_type'):
                    detail = f"{contract['item_type'].replace('_', ' ').title()} | {detail}"
                text_width = max(1, card.width - contract_button_width - metrics.gap - 38)
                self.draw_text_in_rect(contract['title'], pygame.Rect(card.left + 14, card.top + 12, text_width, 24), 21, UI_TITLE_COLOR, align="left", max_lines=1)
                self.draw_text_in_rect(contract['description'], pygame.Rect(card.left + 14, card.top + 39, text_width, 24), 16, UI_TEXT_COLOR, align="left", max_lines=1)
                self.draw_text_in_rect(detail, pygame.Rect(card.left + 14, card.top + 63, text_width, 22), 15, YELLOW, align="left", max_lines=1)
            self.ui_manager.draw_ui(self.screen)
            pygame.display.flip()

        for element in self.ui_elements['hub_station_menu']:
            element.kill()
        self.ui_elements['hub_station_menu'] = []

    def show_sell_inventory_menu(self):
        """Show the menu for selling inventory items"""
        # Clear existing UI elements
        for element in self.ui_elements['sell_inventory']:
            element.kill()
        self.ui_elements['sell_inventory'] = []

        metrics, menu_bg_rect, nav_rect, content_rect, footer_rect = dashboard_layout(SCREEN_WIDTH, SCREEN_HEIGHT, width_ratio=0.9, height_ratio=0.84)
        content_body = self.get_dashboard_body(menu_bg_rect, content_rect)
        self.create_dashboard_nav(nav_rect, active_label="Sell")

        # Create back button
        button_width = 200
        button_height = metrics.button_height
        sell_all_button_rect, back_button_rect = action_bar(footer_rect, 2, button_width, button_height, metrics.small_gap)
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['sell_inventory'].append(back_button)

        # Create "Sell All" button
        sell_all_button = pygame_gui.elements.UIButton(
            relative_rect=sell_all_button_rect,
            text="Sell All",
            manager=self.ui_manager
        )
        self.ui_elements['sell_inventory'].append(sell_all_button)

        ticker_rect = pygame.Rect(content_body.left, content_body.top, content_body.width, min(92, max(76, content_body.height // 4)))
        slot_area = pygame.Rect(content_body.left, ticker_rect.bottom + metrics.gap, content_body.width, content_body.bottom - ticker_rect.bottom - metrics.gap)
        slot_cells = grid_rects(slot_area, 8, 4, metrics.small_gap, aspect=0.88)
        slot_size = max(46, min(74, min(cell.width for cell in slot_cells) - 12 if slot_cells else 64))

        sell_buttons = []
        for i in range(8):
            cell = slot_cells[i]
            x = cell.centerx - slot_size // 2
            y = cell.top + 8
            sell_button = pygame_gui.elements.UIButton(
                relative_rect=pygame.Rect(cell.left + 8, y + slot_size + 6, cell.width - 16, 26),
                text="Sell",
                manager=self.ui_manager,
                object_id=f"sell_button_{i}"
            )
            sell_buttons.append(sell_button)
            self.ui_elements['sell_inventory'].append(sell_button)

        # Sell inventory loop
        running = True
        while running and self.state == GameState.SELL_INVENTORY:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key explicitly
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.go_back(GameState.HUB_STATION_MENU, "Escape key pressed in sell inventory")
                    running = False
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                if self.handle_dashboard_nav_event(event):
                    running = False
                    continue

                # Handle button clicks
                if event.type == pygame.USEREVENT:
                    if event.user_type == pygame_gui.UI_BUTTON_PRESSED:
                        if event.ui_element == back_button:
                            self.go_back(GameState.HUB_STATION_MENU, "Back button clicked in sell inventory")
                            running = False
                        elif event.ui_element == sell_all_button:
                            # Sell all inventory items
                            total_credits = 0
                            for i, slot in enumerate(self.player.inventory.slots):
                                if slot:
                                    # Find the value of this item type
                                    for debris_type in Debris.DEBRIS_TYPES:
                                        if debris_type['name'] == slot['type']:
                                            item_value = int(debris_type['value'] * self.market_multipliers.get(slot['type'], 1.0))
                                            total_credits += item_value * slot['quantity']
                                            break
                                    # Clear the slot
                                    self.player.inventory.slots[i] = None

                            # Add credits
                            self.credits += total_credits

                            # Show message
                            self.show_power_up_message = True
                            self.power_up_message = f"Sold all items for {total_credits} credits!"
                            self.power_up_message_time = time.time()
                        
                        # Check for individual sell buttons
                        for i, button in enumerate(sell_buttons):
                            if event.ui_element == button and self.player.inventory.slots[i]:
                                keys = pygame.key.get_pressed()
                                if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
                                    qty = self.player.inventory.slots[i]['quantity']
                                else:
                                    qty = 1
                                self.sell_item(i, quantity=qty)

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw sell inventory screen
            self.draw_stars()
            self.draw_dashboard_shell(menu_bg_rect, nav_rect, content_rect, "Sell Inventory", f"Credits {self.credits}", active_label="Sell")
            self.draw_card(ticker_rect)
            
            # Label for ticker
            self.draw_text_in_rect("Market Rates", pygame.Rect(ticker_rect.left + 14, ticker_rect.top + 8, ticker_rect.width - 28, 20), 18, YELLOW, align="left", max_lines=1)
            
            sellable_types = ['satellite', 'space_junk', 'iron_refinery', 'meteorite_iron']
            display_names = {
                'satellite': 'Satellite',
                'space_junk': 'Space Junk',
                'iron_refinery': 'Refinery Iron',
                'meteorite_iron': 'Meteorite Iron'
            }
            col_width = ticker_rect.width / len(sellable_types)
            for debris_type in Debris.DEBRIS_TYPES:
                name = debris_type['name']
                if name not in sellable_types:
                    continue
                
                sellable_idx = sellable_types.index(name)
                col_x = ticker_rect.x + sellable_idx * col_width + col_width / 2
                
                multiplier = self.market_multipliers.get(name, 1.0)
                pct_shift = int((multiplier - 1.0) * 100)
                
                if pct_shift > 0:
                    shift_str = f"+{pct_shift}%"
                    arrow_str = " up"
                    color = GREEN
                elif pct_shift < 0:
                    shift_str = f"{pct_shift}%"
                    arrow_str = " down"
                    color = RED
                else:
                    shift_str = "0%"
                    arrow_str = ""
                    color = WHITE
                
                # Draw small icon
                try:
                    item_image = load_image(debris_type['image'], scale=0.03)
                    img_rect = item_image.get_rect(midleft=(col_x - 68, ticker_rect.centery + 12))
                    self.screen.blit(item_image, img_rect)
                except Exception:
                    pass
                
                self.draw_text(display_names[name], 14, col_x + 10, ticker_rect.centery + 3, WHITE)
                self.draw_text(f"{debris_type['value']} -> {int(debris_type['value'] * multiplier)} cr ({shift_str}{arrow_str})", 12, col_x + 10, ticker_rect.centery + 21, color)

            for i in range(8):
                cell = slot_cells[i]
                self.draw_card(cell)
                x = cell.centerx - slot_size // 2
                y = cell.top + 8

                # Draw slot background
                slot_rect = pygame.Rect(x, y, slot_size, slot_size)
                draw_box(self.screen, slot_rect, fill=(14, 17, 24, 210), border=PALETTE.border_soft, radius=6)

                # Draw item if slot is not empty
                slot_data = self.player.inventory.slots[i]
                if slot_data:
                    sell_buttons[i].enable()
                    # Draw item icon based on type
                    item_type = slot_data['type']
                    quantity = slot_data['quantity']

                    # Find the debris type to get the image and value
                    item_value = 0
                    for debris_type in Debris.DEBRIS_TYPES:
                        if debris_type['name'] == item_type:
                            # Draw a scaled version of the debris image
                            item_image = load_image(debris_type['image'], scale=0.04)
                            item_rect = item_image.get_rect(center=(x + slot_size//2, y + slot_size//2 - 10))
                            self.screen.blit(item_image, item_rect)
                            # Apply market multiplier!
                            multiplier = self.market_multipliers.get(item_type, 1.0)
                            item_value = int(debris_type['value'] * multiplier)
                            break

                    # Draw quantity
                    self.draw_text(str(quantity), 16, x + slot_size//2, y + slot_size - 15, WHITE)

                    # Draw value underneath individual sell button
                    total_value = item_value * quantity
                    self.draw_text_in_rect(f"{total_value} credits", pygame.Rect(cell.left + 8, y + slot_size + 36, cell.width - 16, 22), 14, YELLOW, max_lines=1)

                else:
                    sell_buttons[i].disable()

            # Draw the Shift-Click to Sell Tip
            self.draw_text_in_rect("Shift-click Sell to move an entire stack.", pygame.Rect(slot_area.left, slot_area.bottom + 4, slot_area.width, 24), 14, UI_MUTED_COLOR, align="left", max_lines=1)

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_profile_select(self):
        """Show the profile selection screen"""
        # Clear existing UI elements
        for element in self.ui_elements['profile_select']:
            element.kill()
        self.ui_elements['profile_select'] = []

        metrics, profile_bg_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.76, 0.74, header=104, footer=58)
        button_width = min(300, max(220, body_rect.width // 2))
        delete_width = min(150, max(120, body_rect.width // 4))
        button_height = metrics.button_height
        button_spacing = metrics.small_gap
        start_y = body_rect.top

        # Create back button
        back_button_rect = pygame.Rect(
            footer_rect.centerx - 75,
            footer_rect.centery - 25,
            150,
            50
        )
        back_button = pygame_gui.elements.UIButton(
            relative_rect=back_button_rect,
            text="Back",
            manager=self.ui_manager
        )
        self.ui_elements['profile_select'].append(back_button)

        # Create profile buttons
        for i in range(3):
            # Check if this profile has a save
            profile_path = self.get_profile_path(i)
            save_file = os.path.join(profile_path, SAVE_FILE_NAME)
            legacy_save_file = os.path.join(profile_path, 'run_state.txt')
            has_save = os.path.exists(save_file) or os.path.exists(legacy_save_file)

            # Create button with appropriate text
            profile_text = f"{self.save_profiles[i]}"
            if has_save:
                profile_text += " (Active Save)"

            # Highlight the current profile
            if i == self.current_save_profile:
                profile_text += " [SELECTED]"

            button_rect = pygame.Rect(
                body_rect.centerx - button_width // 2 - (delete_width // 2 + 10 if has_save else 0),
                start_y + i * (button_height + button_spacing),
                button_width,
                button_height
            )
            profile_button = pygame_gui.elements.UIButton(
                relative_rect=button_rect,
                text=profile_text,
                manager=self.ui_manager
            )
            self.ui_elements['profile_select'].append(profile_button)

            # Add delete button for profiles with active saves
            if has_save:
                delete_button_rect = pygame.Rect(
                    button_rect.right + 12,
                    start_y + i * (button_height + button_spacing),
                    delete_width,
                    button_height
                )
                delete_button = pygame_gui.elements.UIButton(
                    relative_rect=delete_button_rect,
                    text="Confirm Delete" if self.pending_delete_profile == i else "Delete Save",
                    manager=self.ui_manager
                )
                self.ui_elements['profile_select'].append(delete_button)

        # Profile selection loop
        running = True
        while running and self.state == GameState.PROFILE_SELECT:
            time_delta = self.clock.tick(FPS) / 1000.0

            # Process events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                # Handle escape key for menu navigation
                if self.handle_escape_key(event):
                    continue

                # Process UI events
                self.ui_manager.process_events(event)
                self.process_ui_events(event)

                # Check if state has changed
                if self.state != GameState.PROFILE_SELECT:
                    running = False

            # Update UI
            self.ui_manager.update(time_delta)

            # Draw menu
            self.draw_stars()
            draw_panel(self.screen, profile_bg_rect.x, profile_bg_rect.y, profile_bg_rect.width, profile_bg_rect.height)
            self.draw_menu_header(profile_bg_rect, header_rect, "SELECT PROFILE", "Choose a save profile")

            # Draw the UI manager
            self.ui_manager.draw_ui(self.screen)

            pygame.display.flip()

    def show_pause_menu(self):
        """Show the pause menu with interactive buttons"""
        button_texts = ["Resume Game", "Options", "Main Menu", "Help/Controls"]
        metrics, panel_rect, header_rect, body_rect, footer_rect = self.menu_layout(0.46, 0.58, header=74, footer=8)
        self.pause_panel_rect = panel_rect
        self.pause_header_rect = header_rect
        self.create_button_stack('pause_menu', button_texts, body_rect, max_width=320)

    def playing(self):
        logging.info("Starting game loop")
        # Game loop
        running = True
        self.is_paused = bool(getattr(self, 'resume_paused_after_menu', False))
        self.resume_paused_after_menu = False
        if self.is_paused:
            self.show_pause_menu()

        # Get loggers
        player_logger = logging.getLogger('cosmic.player')
        entity_logger = logging.getLogger('cosmic.entity')
        perf_logger = logging.getLogger('cosmic.performance')

        # Play game music if not already playing
        if self.current_music != 'game':
            logging.debug("Starting game music")
            self.play_music('game')

        # Log start of gameplay session
        player_logger.info(f"Starting gameplay session | Level: {self.level} | Difficulty: {self.difficulty}")

        # Variables for frame time tracking
        frame_start_time = 0

        while running and self.state == GameState.PLAYING:
            # Start timing this frame
            frame_start_time = time.time()

            # Get the time delta and FPS
            dt = self.clock.tick(FPS) / 1000.0
            current_fps = self.clock.get_fps()

            # Update FPS tracking for developer stats
            current_time = time.time()
            if current_time - self.last_fps_update > 0.5:  # Update every half second
                self.fps_values.append(current_fps)
                if len(self.fps_values) > 10:  # Keep only the last 10 values
                    self.fps_values.pop(0)
                self.last_fps_update = current_time

            # Log performance metrics if enabled
            if self.performance_logging_enabled:
                log_performance_metrics(self)

                # Log technical optimizations (garbage collection, etc.) every 30 seconds
                current_time = time.time()
                if current_time - getattr(self, 'last_gc_log_time', 0) >= 30:
                    self.last_gc_log_time = current_time
                    gc_duration = log_technical_optimizations()
                    # Store GC duration for performance tracking
                    self.last_gc_duration = gc_duration

            # Calculate frame time from previous frame
            if frame_start_time > 0:
                self.frame_time = (time.time() - frame_start_time) * 1000  # Convert to milliseconds

            # Process input/events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                elif event.type == pygame.VIDEORESIZE:
                    self.change_resolution(event.w, event.h)
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_p or event.key == pygame.K_ESCAPE:
                        # If already paused and escape is pressed, unpause
                        if self.is_paused and event.key == pygame.K_ESCAPE:
                            self.is_paused = False
                        # Otherwise toggle pause state
                        else:
                            self.is_paused = not self.is_paused  # Toggle pause state
                            if self.is_paused:
                                # Show pause menu when paused
                                self.show_pause_menu()
                    elif event.key == pygame.K_TAB:
                        # Open inventory
                        self.push_state(GameState.INVENTORY, "Tab key pressed")
                    # Ammo type selection
                    elif event.key == pygame.K_1:
                        self.player.current_ammo_type = 'basic'
                        self.show_power_up_message = True
                        self.power_up_message = f"Ammo: Basic ({self.player.ammo['basic']})"
                        self.power_up_message_time = time.time()
                    elif event.key == pygame.K_2:
                        self.player.current_ammo_type = 'explosive'
                        self.show_power_up_message = True
                        self.power_up_message = f"Ammo: Explosive ({self.player.ammo['explosive']})"
                        self.power_up_message_time = time.time()
                    elif event.key == pygame.K_3:
                        self.player.current_ammo_type = 'piercing'
                        self.show_power_up_message = True
                        self.power_up_message = f"Ammo: Piercing ({self.player.ammo['piercing']})"
                        self.power_up_message_time = time.time()
                    elif event.key == pygame.K_F3:
                        # Toggle developer stats display
                        self.show_dev_stats = not self.show_dev_stats
                        logging.debug(f"Developer stats display: {'ON' if self.show_dev_stats else 'OFF'}")

                # Process UI events when paused
                if self.is_paused:
                    self.ui_manager.process_events(event)
                    self.process_ui_events(event)

            # Only update game state if not paused
            if not self.is_paused:
                # Spawn objects
                self.spawn_debris()
                self.spawn_hazard()
                self.spawn_power_up()
                self.update_sector_events(dt)

                # Ensure hub station is spawned
                if not self.hub_station:
                    logging.debug("No hub station found, attempting to spawn one")
                    try:
                        self.spawn_hub_station()
                        logging.debug("Hub station spawned successfully")
                    except Exception as e:
                        logging.error(f"Error spawning hub station: {str(e)}", exc_info=True)

                # Update
                # Store previous thrusting state
                was_thrusting = self.player.is_thrusting

                # Check if player wants to shoot
                shoot_requested = self.player.update(dt)

                # Handle thrust sounds with improved consistency
                current_time = pygame.time.get_ticks()

                if self.player.is_thrusting:
                    # Player is thrusting - play thrust sound if it's not already playing or has finished
                    if current_time - self.thrust_sound_time > self.thrust_sound_duration:
                        self.play_sound('thrust')
                        self.thrust_sound_time = current_time
                elif was_thrusting and not self.player.is_thrusting:
                    # Player stopped thrusting - play cooldown sound if enough time has passed since last cooldown
                    if current_time - self.thrust_cooldown_time > self.thrust_cooldown_duration:
                        self.play_sound('thrust_cooldown')
                        self.thrust_cooldown_time = current_time

                # Update all other sprites
                for sprite in self.all_sprites:
                    if sprite != self.player:  # Skip player as we already updated it
                        sprite.update(dt)

                # Apply Gravity Well attraction physics!
                self.apply_gravity_wells(dt)

                # Handle shooting if requested
                if shoot_requested:
                    # Create a projectile if player can shoot
                    projectile = self.player.shoot()
                    if projectile:
                        self.projectiles.add(projectile)
                        self.all_sprites.add(projectile)
                        # Play junk cannon sound effect
                        self.play_sound('junk_cannon')

                # Check collisions
                try:
                    # Removed per-frame collision check logging
                    self.check_collisions()
                except Exception as e:
                    logging.error(f"Error during collision detection: {str(e)}", exc_info=True)

                # Check for projectile-hazard collisions
                try:
                    # Removed per-frame projectile collision check logging
                    self.check_projectile_hazard_collisions()
                except Exception as e:
                    logging.error(f"Error during projectile-hazard collision detection: {str(e)}", exc_info=True)

                # Check for level completion based on XP
                if self.xp >= self.xp_to_next_level:
                    logging.info(f"Level {self.level} completed! XP: {self.xp}/{self.xp_to_next_level}")
                    self.play_sound('level_complete')
                    # Store excess XP to carry over to the next level
                    excess_xp = self.xp - self.xp_to_next_level
                    self.level += 1
                    # Calculate XP needed for next level (increases with each level)
                    self.xp_to_next_level = 100 * (self.level * 1.5)  # Exponential increase in XP requirements
                    # Reset XP and add any excess from previous level
                    self.xp = excess_xp
                    logging.info(f"Advancing to level {self.level} with target {self.xp_to_next_level} XP, carried over {excess_xp} XP")
                    # Set level completion message
                    self.show_level_message = True
                    self.level_message_time = time.time()

                self.complete_contract_if_ready()

            # Update camera to center on player
            target_offset_x = SCREEN_WIDTH // 2 - self.player.rect.centerx
            target_offset_y = SCREEN_HEIGHT // 2 - self.player.rect.centery

            # Smooth camera movement (lerp)
            camera_lerp = 1.0 - (0.9 ** get_frame_scale(dt))
            self.camera_offset_x += (target_offset_x - self.camera_offset_x) * camera_lerp
            self.camera_offset_y += (target_offset_y - self.camera_offset_y) * camera_lerp

            # Draw / render
            # No need to fill the screen as the background image will be drawn by draw_stars
            self.draw_stars()  # Draw starry background

            # Draw all sprites with camera offset
            for sprite in self.all_sprites:
                # Store original position
                original_x = sprite.rect.x
                original_y = sprite.rect.y

                # Apply camera offset for drawing
                sprite.rect.x += int(self.camera_offset_x)
                sprite.rect.y += int(self.camera_offset_y)

                # Draw the sprite
                self.screen.blit(sprite.image, sprite.rect)

                # Restore original position
                sprite.rect.x = original_x
                sprite.rect.y = original_y

            self.draw_vacuum_range()
            self.draw_station_indicator()
            self.show_hub_station_prompt_if_in_range()
            self.draw_game_hud()
            self.draw_notification_stack()

            # Show pause menu if game is paused
            if self.is_paused:
                # Create a semi-transparent overlay for the entire screen
                self.screen.blit(get_filled_surface(SCREEN_WIDTH, SCREEN_HEIGHT, (0, 0, 0, 128)), (0, 0))

                panel_rect = getattr(self, "pause_panel_rect", centered_panel(SCREEN_WIDTH, SCREEN_HEIGHT, 0.46, 0.58))
                header_rect = getattr(self, "pause_header_rect", pygame.Rect(panel_rect.left, panel_rect.top + 20, panel_rect.width, 70))

                # Use draw_panel
                draw_panel(self.screen, panel_rect.x, panel_rect.y, panel_rect.width, panel_rect.height)

                # Draw pause title
                self.draw_text_in_rect("PAUSED", header_rect, 48, color=PAUSE_TITLE_COLOR, max_lines=1)

                # Update and draw the UI manager for the pause menu buttons
                time_delta = self.clock.get_time() / 1000.0
                self.ui_manager.update(time_delta)
                self.ui_manager.draw_ui(self.screen)

            # Show developer stats if enabled (F3)
            self.show_developer_stats()

            pygame.display.flip()

        logging.info("Exiting game loop")

def main():
    """Run Cosmic Cleanup."""
    try:
        logging.info(f"Starting {TITLE} game")
        game = Game()
        logging.info("Game object initialized, starting game loop")
        game.run()
    except Exception as e:
        logging.critical(f"Unhandled exception in main game loop: {str(e)}", exc_info=True)
        pygame.quit()
        sys.exit(1)


# Run the game
if __name__ == '__main__':
    main()
