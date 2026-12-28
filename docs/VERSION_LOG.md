# Cosmic Cleanup - Version Log

This document tracks all significant changes, updates, and version history for the Cosmic Cleanup game.

## Version 0.28.0 - [Current]

### Added
- Added run contracts with sector-specific objectives, station contract selection, HUD progress, completion rewards, and save persistence.
- Added named sector routing with spawn and reward modifiers for Open Orbit, Debris Cloud, Mine Belt, and Refinery Wake.
- Added mid-run sector events including solar flares, magnetic surges, and supply drift.
- Added drift brake movement control on Ctrl for tactical velocity management.
- Connected repair kit consumables, explosive ammo area damage, piercing ammo penetration, and gravity-well hazard contract progress.
- Added regression tests for menu routing, crafting consumables, projectile behaviors, and gravity-well contract progress.

### Changed
- Reorganized project folders so shipped media lives under `assets/`, player data and logs live under `data/`, documentation lives under `docs/`, and generated reports live under `reports/`.
- Restored main-menu access to ship upgrades and exposed upgrade benefit previews in the shop.

## Version 0.27.3 - [Previous]

### Changed
- Improved menu navigation by implementing a stack-based state history to prevent infinite back-navigation loops.
- Overhauled window scaling by making all game menus cleanly regenerate UI layouts on resize, removing legacy and broken scaling code.

## Version 0.27.1 - [Previous]

### Changed
- Major performance optimization: implemented dynamic rotation and scaling caches (`get_rotated_image`, `get_scaled_image`) to eliminate per-frame `pygame.transform` overhead for player, debris, hazards, and powerups.
- Fixed an infinite memory leak in `load_image` caused by scaling surfaces with continuous float values by rounding scale factors.

## Version 0.27.0 - [Previous]

### Added
- Refactored the project into a `cosmic_cleanup` package while preserving `python main.py`.
- Added `python -m cosmic_cleanup` module launch support.
- Added versioned JSON profile saves at `profiles/profileN/save.json`.
- Added persistent settings for volume, resolution, difficulty, and performance logging.
- Added headless unit tests for core gameplay and save-system regressions.
- Added `requirements.txt` with the actual runtime dependencies.

### Changed
- Centralized version display/logging at 0.27.0.
- Reduced repeated asset/font work with scaled image and font caches.
- Updated README to remove unused experimental dependencies and document current controls/features.
- Reworked stat recalculation so difficulty, upgrades, and skills do not stack repeatedly.

### Fixed
- Fixed shield hits incorrectly reducing hull health.
- Fixed damage logging crash caused by stale `oxygen` references.
- Fixed debris despawn crashes from undefined `game` references.
- Fixed emergency boost visuals/state ending after one frame.
- Added projectile lifetime/distance cleanup.
- Fixed inventory UI creating salvage buttons every frame.
- Fixed hull UI to use actual max health.
- Fixed profile save detection/deletion to account for JSON saves.
- Fixed legacy run-state loading angle validation.
- Fixed run statistics double counting across repeated saves.

## Version 0.26.2

### Added
- Implemented emergency boost movement mechanic:
  - Added Shift key control for quick burst of speed
  - Implemented 3-second cooldown between boosts
  - Added visual feedback with red ship color during boost
  - Balanced with increased fuel consumption and engine heat
  - Updated README with new control information
- Improved logging of performance and game events:
  - Enhanced performance metrics tracking for better diagnostics
  - Added detailed logging of game events for debugging
  - Implemented comprehensive system information logging
  - Added periodic performance summaries for long sessions
  - Improved error handling and reporting in logs

## Version 0.26.0

### Added
- Implemented inventory system:
  - Added player inventory for storing collected items
  - Created inventory UI with item slots and descriptions
  - Implemented item management functionality
  - Added persistent inventory between game sessions
  - Created item usage mechanics for consumables
  - Added inventory capacity limits based on player level
- Added developer statistics display (toggled with F3 key):
  - Shows real-time FPS and performance metrics
  - Displays object counts (debris, hazards, power-ups, projectiles)
  - Shows player position and velocity information
  - Provides game state information for debugging
  - Includes screen resolution and other technical details

### Changed
- Enhanced UI system with improved consistency and scalability:
  - Created reusable UI panel drawing function with gradient backgrounds
  - Implemented consistent status bar system with color gradients
  - Replaced hardcoded UI values with screen-relative calculations
  - Improved visual styling with better borders and backgrounds
  - Enhanced HUD panels with gradient backgrounds for better visibility
  - Standardized UI colors and styling across all game elements
  - Improved code maintainability with reusable UI components

### Fixed
- Fixed permadeath implementation to properly delete all save files:
  - Added deletion of skills.txt file when player dies
  - Added deletion of skills.txt file when save is manually deleted
  - Ensured complete profile reset on death for true permadeath experience

## Version 0.25.0

### Added
- Enhanced pause menu with interactive buttons:
  - Replaced basic pause text with fully interactive menu
  - Added Resume Game button to unpause the game
  - Added Options button to access settings while paused
  - Added Main Menu button to exit to the main menu
  - Added Help/Controls button to access the tutorial
  - Implemented proper UI navigation and event handling
  - Created consistent visual style matching other game menus

## Version 0.24.0

### Added
- Implemented RPG-style skill tree progression system:
  - Created three skill paths: Pilot, Engineer, and Collector
  - Added 15 unique skills with different effects and prerequisites
  - Implemented XP-based skill unlocking system
  - Added skill tree UI with visual connections between skills
  - Created detailed skill information display with hover tooltips
  - Added persistent skill saving between game sessions
  - Implemented skill effects that enhance player abilities
- Added Skill Tree button to main menu and hub station menu
- Implemented skill effects application system that enhances player attributes

### Changed
- Removed Ship Upgrades button from main menu to streamline the user interface
- Removed Skill Tree button from main menu to further streamline the interface (still accessible from hub station)
- Rebalanced XP gain system for faster progression:
  - Increased base XP gain by 50%
  - Enhanced combo bonus XP from 2 to 3 per combo count
  - Improved overall progression speed to better match skill tree advancement

## Version 0.23.0

### Changed
- Completely removed the high score system from the game for streamlined experience
- Further improved the in-game HUD for better gameplay experience:
  - Relocated ship status panel to bottom left corner for better visibility
  - Removed numerical values from health, fuel, and heat bars for cleaner visual display
  - Implemented color gradients for status bars:
    - Health bar: green to red gradient based on health level
    - Fuel bar: blue to purple to red gradient based on fuel level
    - Heat bar: yellow to orange to red gradient based on heat level
  - Kept numerical display for XP bar to maintain progression clarity
- Completely redesigned the in-game HUD for improved organization and readability:
  - Created dedicated panels with semi-transparent backgrounds for better visibility
  - Organized HUD elements into logical groups (Ship Status and Mission Status)
  - Improved visual consistency across all UI elements
  - Added clear visual hierarchy with panel titles and consistent styling
  - Redesigned status bars with more compact and informative layout
  - Added dedicated panel for active effects that only appears when needed
  - Improved readability of all HUD elements against game backgrounds
- Enhanced notification system with consistent styling:
  - Redesigned level completion, power-up, combo, and hazard destroyed messages
  - Updated hub station prompt with improved visibility and consistent styling
  - Enhanced pause screen with dedicated panel and improved readability
- Updated debris asset names for better clarity and visual representation:
  - Renamed 'debris_white.png' to 'debris_circuitboard.png'
  - Renamed 'debris_yellow.png' to 'debris_fuelcannister.png'
  - Renamed 'debris_green.png' to 'debris_ice.png'
  - Added backward compatibility for deprecated asset names
- Added new debris type 'iron_refinery' using 'debris_ironrefinery.png' asset to the spawn list

## Version 0.22.0

### Added
- Implemented roguelike elements:
  - Added roguelike progression system with save points at space stations
  - Implemented permadeath mechanics (game over deletes the current run)
  - Created run statistics tracking system to record player achievements
  - Added themed procedurally generated areas with unique characteristics:
    - Asteroid fields with larger meteors and valuable satellites
    - Radiation zones with pulsing mines and fuel tanks
    - Debris clouds with faster-moving objects and space junk
  - Added increasing challenge based on player level:
    - Faster spawn rates at higher levels
    - Multiple objects spawning simultaneously at higher levels
    - More hazardous environments in later levels
- Added yellow arrow indicator that points to the nearest space station when it's off-screen
- Implemented XP system for player progression:
  - Added XP rewards for collecting debris and completing missions
  - Created XP-based level progression with increasing requirements
  - Added XP bar to the HUD for visual progress tracking

### Changed
- Enhanced space station functionality to serve as save points in the roguelike progression
- Modified game over handling to implement permadeath mechanics
- Improved procedural generation to create more varied and challenging gameplay
- Adjusted spawn systems to scale with player level for progressive difficulty
- Cleaned up HUD by removing debris counter from display to reduce UI clutter
- Simplified UI to rely on XP system for progression tracking instead of debris counter

### Fixed
- Resolved crash in spawn_hazard function caused by invalid random range parameters
- Improved error handling in spawn functions to prevent empty range errors
- Enhanced robustness of level-based spawn count calculations
- Fixed bug where the station indicator arrow would incorrectly position at the center of the player's sprite
- Fixed disconnect between XP and leveling system where players could reach higher levels while the XP bar showed incomplete progress

## Version 0.21.0

### Added
- Implemented new audio assets for engine sounds:
  - Added thrust sound effect that plays when the engine is activated
  - Added engine cooldown sound effect that plays when the engine stops thrusting
- Enhanced player feedback with audio cues for engine activity
- Added hub station to the game:
  - Implemented hub_station.png asset for saving and purchasing upgrades
  - Set up spawning of the hub station at a distance from the player
  - Added slow rotation effect for visual appeal
- Fully implemented space station functionality:
  - Added player-station interaction when in proximity
  - Implemented visual indicator (green circle) when player is near the station
  - Added "Press E to dock" prompt when player is in range
  - Implemented automatic game saving when docking at the station
  - Connected the upgrade shop to the space station for in-game upgrades
  - Added state management to return to gameplay after using the station

### Changed
- Implemented sound effects volume control in options menu
- Rebalanced audio volume levels for better game experience
- Adjusted thrust sound effects to be less intrusive
- Ensured engine thrust sound is only played when player is actively thrusting
- Enhanced upgrade shop to work both from main menu and during gameplay
- Improved game state management to track previous states for smoother transitions

## Version 0.20.1

### Fixed
- Resolved UI overlapping issue when entering different menus by properly clearing UI elements during state transitions
- Fixed UI disappearing issue when changing screen resolution by implementing proper UI recreation
- Improved menu system stability with better state management
- Enhanced resolution change handling to maintain UI consistency across different screen sizes


## Version 0.20.0

### Changed
- Redesigned speedometer to display directional speed (-100 to 100) instead of magnitude percentage
- Implemented directional speed calculation based on player's facing direction
- Removed speedometer bar visualization for cleaner UI
- Added color-coded speed text that changes based on speed value
- Limited reverse speed to 20% of maximum forward speed
- Enhanced difficulty system with more dynamic adjustments:
  - Adjusted debris type distribution based on difficulty (more valuable debris in Easy, less in Hard/Cosmic)
  - Adjusted hazard type distribution based on difficulty (more floating hazards in Easy, more pulsing hazards in Hard/Cosmic)
  - Implemented difficulty-based speed scaling for both debris and hazards (slower in Easy, faster in Hard/Cosmic)


## Version 0.19.0

### Added
- Implemented Ship Upgrade System with five upgrade categories:
  - Engines: Improves thrust, speed, and heat management
  - Hull: Increases health and damage resistance
  - Vacuum: Extends debris collection range
  - Weapons: Reduces shooting cooldown
  - Oxygen: Increases fuel capacity and efficiency
- Added Ship Upgrades screen accessible from main menu
- Implemented scrap metal currency earned by collecting debris
- Created persistent upgrade system that saves between game sessions
- Added visual feedback for current upgrade levels and costs

### Changed
- Updated main menu with new Ship Upgrades button
- Modified debris collection to award scrap metal based on debris type
- Enhanced player ship attributes based on purchased upgrades
- Improved game balance with upgrade progression system

## Version 0.18.0

### Added
- Implemented difficulty levels system with four options: Easy, Normal, Hard, and Cosmic
- Added difficulty selection to the options menu
- Created dynamic game parameter adjustment based on difficulty level
- Added variable spawn rates for debris and hazards based on difficulty
- Implemented difficulty-based fuel consumption rates
- Added difficulty-based engine heat management
- Implemented difficulty-based player health

### Changed
- Updated options menu with new difficulty toggle button
- Adjusted game balance for different difficulty levels
- Modified spawn systems to use difficulty-based intervals

## Version 0.17.0

### Added
- Implemented name input functionality on the game over screen for high scores
- Added screen resolution options in the settings menu with multiple resolution choices
- Added ability to dynamically resize the game window and reposition UI elements

### Changed
- Enhanced high score system to store player names with their scores
- Improved game over screen with interactive name input field
- Updated options menu with new resolution toggle button

## Version 0.16.0

### Changed
- Simplified resource system by removing oxygen and using only fuel
- Updated all UI elements to reference fuel instead of oxygen
- Updated tutorial and game over messages to reflect the change

## Version 0.15.0

### Added
- Implemented engine heat system that increases when thrusting and decreases when idle
- Added variable fuel consumption based on engine heat and thrust usage
- Added visual heat indicator with color-coded bar in the UI
- Improved debris spawning to prevent random pop-in by spawning outside player's view

### Changed
- Modified fuel system to use less fuel when idle and more when thrusting
- Enhanced fuel consumption to increase as engines get hotter
- Updated UI to display engine heat level alongside fuel

## Version 0.14.0

### Changed
- Removed screen wrapping ("Pac-man" effect) since the camera now follows the player
- Improved ship rotation system to completely eliminate flickering
- Enhanced power-up visual effects to work properly with rotation

### Fixed
- Fixed ship randomly teleporting by removing screen wrapping code
- Resolved persistent rotation flickering by ensuring consistent rotation application
- Fixed interaction between power-up effects and ship rotation

## Version 0.13.0

### Added
- Implemented camera system that centers the view on the player ship
- Added parallax effect to background elements for enhanced depth perception
- Smooth camera movement with interpolation for fluid transitions

### Changed
- Optimized ship rotation to eliminate flickering
- Improved background star rendering with camera-relative positioning
- Enhanced distant planet rendering with camera offset

### Fixed
- Fixed ship rotation flickering issue by only updating rotation when angle changes
- Resolved issue with ship moving off-screen during gameplay

## Version 0.12.0

### Added
- Implemented Asteroids-style 0g inertia movement system
- Added rotation controls (A/D keys) for the player ship
- Added forward thrust (W key) and weaker reverse thrust (S key)
- Implemented screen wrapping for all game objects
- Added directional shooting based on player ship orientation

### Changed
- Completely revamped movement system from direct control to physics-based inertia
- Changed debris and hazards to float slowly in space rather than scrolling from top to bottom
- Modified all game objects to have random movement directions
- Adjusted speeds and rotations for all objects to create a space-floating feel
- Updated README with new control scheme information
- Removed Speed power-up (functionality no longer fits with inertia-based movement)

## Version 0.11.0

### Added
- Implemented shooting mechanic allowing players to use collected junk as ammo against hazards
- Added Projectile class for player shots
- Added visual and audio feedback for shooting and destroying hazards
- Added point reward system for destroying hazards
- Added cooldown timer for shooting to prevent rapid firing
- Updated README with information about the new shooting feature

### Changed
- Modified hazard collision system to handle projectile-hazard collisions
- Enhanced player controls to include shooting with space bar
- Adjusted scoring system to include points for destroying hazards
- Implemented point cost for shooting (1 point per shot)

## Version 0.10.0

### Added
- Implemented distant planet background with parallax effect for enhanced depth perception
- Added functional vacuum power-up that automatically collects nearby debris
- Added visual indicator for vacuum power-up range
- Enhanced parallax effect with multiple layers moving at different speeds

### Changed
- Updated power-up system to include vacuum functionality
- Deprecated speed power-up (temporarily removed from spawn pool)
- Improved visual feedback for active power-ups
- Enhanced distant planet parallax effect to create better depth perception by placing it between background and stars
- Modified planet movement to slowly drift across the screen without looping for improved sense of scale and distance

## Version 0.9.0

### Added
- Implemented fuel/oxygen system that depletes over time
- Added visual indicator for oxygen level with color-coded bar
- Added oxygen refill mechanism through yellow fuel tank debris
- Added game over condition when oxygen runs out
- Enhanced game over screen with reason for game over (out of oxygen or ship destroyed)
- Updated tutorial and README with information about the oxygen system

### Changed
- Yellow fuel tank debris now serves dual purpose: points and oxygen refill
- Game over can now occur from either health depletion or oxygen depletion
- Enhanced player feedback with oxygen level warnings

## Version 0.8.0

### Added
- Integrated high-quality image assets for game objects:
  - Detailed player ship sprite
  - Multiple debris types with unique visuals
  - Hazard types (meteors and space mines)
  - Shield power-up with visual effects
  - High-quality background image for enhanced visual appeal
- Implemented robust asset loading system with error handling
- Added image caching to improve performance
- Created fallback mechanisms for missing audio files

### Changed
- Replaced procedurally generated graphics with sprite-based visuals
- Enhanced visual effects with scaling and rotation animations
- Improved error handling for sound and music playback
- Added graceful degradation when assets are missing
- Optimized resource loading and management

### Fixed
- Resolved potential crashes related to missing sound files
- Fixed issues with music playback between game states
- Improved stability when loading external resources

## Version 0.7.0

### Added
- Interactive menu system with clickable buttons
- Main menu with options for:
  - Starting the game
  - Adjusting options
  - Viewing high scores
  - Accessing the tutorial
- Options menu with music volume control
- High score system with persistent storage
- Tutorial screen with game instructions
- Visual enhancements to menu screens with parallax backgrounds

### Changed
- Enhanced game over screen with high score recognition
- Improved navigation between different game states
- Updated UI with consistent visual style across all screens

## Version 0.6.0

### Added
- Parallax scrolling background with multiple star layers for depth effect
- Detailed ship graphics with animated engine exhaust
- Multiple debris types with unique appearances and point values:
  - Satellites with solar panels
  - Fuel tanks with detailed markings
  - Space junk with irregular shapes
- Multiple hazard types with unique behaviors:
  - Meteors that rotate as they fall
  - Solar flares that pulse in size
  - Space mines that move in zigzag patterns
- Animated power-ups with distinctive visuals:
  - Shield power-up with protective bubble design
  - Speed power-up with lightning bolt design
  - Vacuum power-up with spiral/vortex design
- Rotation and animation effects for game objects

### Changed
- Replaced all placeholder graphics with more detailed designs
- Enhanced visual feedback for player damage and power-ups
- Improved object animations and movement patterns
- Added floating and pulsing effects to power-ups

## Version 0.5.0

### Added
- Background music system with different tracks for:
  - Menu screen
  - Gameplay
  - Game over screen
- Music volume control
- Automatic music transitions between game states

### Changed
- Improved audio experience with continuous background music
- Enhanced game atmosphere with state-specific music

## Version 0.4.0

### Added
- Sound effects system with sounds for:
  - Debris collection
  - Hazard collisions
  - Power-up collection
  - Level completion
  - Game over
- Combo system for collecting debris in quick succession:
  - Bonus points based on combo count
  - Visual feedback showing combo count and bonus points
  - Combo timer that resets if debris isn't collected quickly enough

### Changed
- Enhanced scoring system with combo multipliers
- Improved visual feedback with combo messages

## Version 0.3.0

### Added
- Power-up system with three different types:
  - Shield: Protects player from one hit
  - Speed Boost: Increases player movement speed
  - Vacuum Range: Extends debris collection range
- Visual feedback for active power-ups (color changes on player ship)
- On-screen messages when power-ups are collected
- Visual feedback when player takes damage (ship flashes red)
- Starry background with twinkling effect
- Level completion messages

### Changed
- Updated player appearance to reflect active power-ups
- Improved collision handling to account for shield power-up
- Changed background from black to dark blue for better visual appeal

### Fixed
- Reset power-up message variables when starting a new game

## Version 0.2.0

### Added
- Level progression system
- Increasing difficulty with each level
- Score tracking
- Health system
- Basic collision detection
- Simple UI showing score, health, level, and debris count

### Changed
- Improved player movement controls
- Enhanced game loop structure

## Version 0.1.0

### Added
- Initial game setup with PyGame
- Basic player ship with movement controls
- Simple debris and hazard objects
- Game state management (menu, playing, game over)
- Basic game loop
