# Wilds Dance Studio

[简体中文](README.md) · **English**

Play VMD dances and Unity Humanoid animations in *Monster Hunter Wilds*. Pose your hunter, bring your Palico and nearby characters into a routine, or frame a group of up to six dancers on one of 11 stages. You can also follow another hunter's dance in the same lobby.

[Get started](#get-started) · [Add songs](#add-songs) · [Track credits](#track-credits) · [Playback and shortcuts](#playback-and-shortcuts) · [Poses and camera controls](#poses-and-camera-controls) · [Dancers and formations](#dancers-and-formations) · [Stages and lighting](#stages-and-lighting) · [Link](#link) · [Troubleshooting](#troubleshooting)

## Get started

1. On Windows x64, install a build of [REFramework](https://github.com/praydog/REFramework) compatible with your game. The player imports motions in the game without Unity or Python.
2. Close the game. Extract the **base package** (`*-base.zip`). Merge `reframework` and `natives` into the folder that contains `MonsterHunterWilds.exe`. If you downloaded `player-base` from GitHub Actions, unpack the outer ZIP first.
3. Enter single-player mode and stand on level ground outside a quest. Open the REFramework menu and expand **Script Generated UI → Wilds Dance Studio**. Click **EN** in the upper right to switch from Simplified Chinese to English.
4. In **Library**, choose *Kawaikute Gomen - Full* and click **Play**. For a full-body view, stop playback, select **Stage → White studio**, turn off **Settings → Camera**, and play again.

The base package includes 11 stages, 85 Kawaii poses, *Kawaikute Gomen - Full*, and the audio components. The **core package** contains the scripts, both player interfaces, native plugins, calibration files, and notices. It requires separate stage and audio installations. Install the K-pop dance pack separately.

> The [original terms for *Kawaikute Gomen - Full*](release/reframework/data/WildsDanceStudio/Songs/VMD/Kawaikute%20Gomen%20-%20Full/ReadMe.txt) prohibit redistribution. Do not share packages containing this track.

**Both native facial expressions and facial shape keys on your hunter require [ShapeKeySystem (SKS)](https://github.com/Dimcirui/ShapeKeySystem).** Download the plugin from the [SKS releases page](https://github.com/Dimcirui/ShapeKeySystem/releases) and install it separately, including its `reframework/data` folder. Enable **Settings → Expression** before starting a track. Dance motions, music, and camera tracks work without SKS.

For a replacement head, check that SKS has selected the matching facial profile for your hunter. The player follows the active SKS bindings for blinks, brow raises, jaw opening, and mouth corners, falling back to key names when needed. For expressions that combine several movements, such as vowels and smiling eyes, it uses dedicated keys when available and otherwise blends existing channels. A single blink key shared by both eyes cannot produce a wink. The player skips expressions that have no matching channels.

### Use the REFF panel

The player includes a web panel. Install [REFF](https://github.com/Monkeysama/REFF/releases) 1.0.5 or a later 1.x release separately and restart the game. Close the REFramework menu, press **Home** (or your custom REFF hotkey), and select **Wilds Dance Studio** (**荒野舞蹈工作台** in Chinese) in the sidebar. Both panels share the library, playback session, stage and playback settings.

- **Library**. Search or filter the list, then select a track to see its record and credits. In narrow windows, open **Track details & settings** for full credits. Press the central play button at the bottom to start. The panel closes automatically. Press **Home** again to pause, seek, skip or stop. The tonearm follows playback progress. Selecting another song during playback switches tracks.
- **Stages**. Select a thumbnail to see a larger preview. Lighting controls appear below the preview on supported stages. The set loads when playback starts. Choose **Current scene**, marked with a location pin, to perform where your hunter is standing.
- **Language**. The web panel follows REFF by default. Click **EN / 中** in the upper right to switch between English and Simplified Chinese. To resume automatic switching, select **Settings → Interface language → Follow REFF**. The player remembers this choice without changing REFF or the native panel. Tracks started here also use the selected language for the now-playing overlay.
- **Theme**. Use the palette button or **Settings → Player theme** to switch between **Follow REFF** (default) and **Midnight Vinyl**, an independent navy and coral palette. Both use REFF's text size. The player remembers your choice.

## Add songs

The library lives in `reframework/data/WildsDanceStudio/Songs/`. Drop a standalone motion into its category folder, or give it a folder of its own to keep the audio, camera, and credits together.

| Type | Standalone file | Track folder |
|---|---|---|
| VMD dance | `VMD/Song.vmd` | `VMD/Song/motion.vmd` |
| Unity dance | `Unity/Song.anim` | `Unity/Song/motion.anim` |
| Unity pose | `Poses/Pose.anim` | `Poses/Pose/motion.anim` |

Click **Library → Refresh** after adding files. The player also scans the library on startup and when scripts reload. The first import builds a cache for later playback. After removing tracks, open **Track details → Clean unused cache** to reclaim space.

- **Unity motions** must be text-format Humanoid AnimationClips. The importer reads body and finger curves, root translation, and rotation. Extract `.anim` files from archives or `.unitypackage` files first. A single animation can keep its original name. If the folder has multiple clips, name the one you want `motion.anim`. Binary clips, Generic animations, hand-only clips, weighted tangents, and external constraints are unsupported.
- **Music** can be an OGG, MP3, or WAV file with the same stem as a standalone motion. In a track folder, use `music.ogg`, `music.mp3`, or `music.wav`.
- **Camera, expressions, and backgrounds** can use `camera.json`, `expression.json`, and `background.json`. VMD motions can include camera keys and facial expressions. A separate `camera.vmd` also works. For a preconverted motion, place `Song/motion.json` under the appropriate category.
- **Separate VMD expressions**. Place `facial.vmd` next to `motion.vmd`. A single expression-only VMD can keep its original name. If there are several, name the one you want `facial.vmd`. Pair a standalone `Song.vmd` with `Song_facial.vmd`. Animated facial channels replace matching channels in the motion and leave the others intact. All dancers in a multi-track song share this file.
- **Track effects and props** load from `effects.json` in the song folder. Keep the accompanying `stage.bin` if present and install the dance pack's `natives` files. Effects and props follow the dancer when you pause or seek. Effects still play with music off. Set effect brightness to zero to hide effects while keeping props visible.
- **Multi-track VMD dances** can share one folder. Put `Motion 1.vmd`, `Motion 2.vmd`, `Cam.vmd`, and one soundtrack together. The library shows a single entry. Use two to six motion files numbered consecutively from 1. If `motion.vmd` is present, the player uses that file alone.
- For online groups, install the same complete set of numbered tracks on each PC. Room assignments determine the motion tracks and spacing is detected automatically.

## Track credits

Open **Library → Track details** to see the motion author, camera author, and original credit. When playback starts, the upper-right overlay shows the credits alongside the title, stage, and group size. It fades out after about seven seconds, or 4.6 seconds for tracks without credits. The overlay remains visible when the game HUD is hidden.

Save a UTF-8 file named `credits.json` next to `motion.anim`, `motion.vmd`, or `motion.json`. All fields are optional. Refresh the library after editing. The motion cache stays valid.

```json
{
  "motion_author": "Kookiemilk",
  "camera_author": "ハルカP (Haruka)",
  "original_credit": "BGM : GFRIEND(여자친구) Motion: Kookiemilk Camera: ハルカP (Haruka)"
}
```

Use `motion_author` for the creator of the motion file and `camera_author` for the creator of the camera track. Keep the complete source attribution in `original_credit`, including the artist's name, original language, and spelling.

## Playback and shortcuts

While playing or paused, use the star (heart in REFF) to toggle a favorite. The adjacent list button adds or removes the current track from **Playlist**, where you can reorder entries. Removing the current track keeps it playing. The next track follows the updated list. Removing an entry leaves its files on disk.

In REFF, you can search, switch categories, and browse favorites during playback. Filtering keeps the current track playing until you select another one. **Recent** keeps the last 20 tracks that started successfully.

**Playback order** applies to the filtered list. Switch between **Once**, **In order**, **Repeat list**, and **Shuffle** in the library during playback. The crossed arrows in the REFF player bar also toggle shuffle. With shuffle on, **Next**, its shortcut, and automatic advance all pick a random track and avoid consecutive repeats when possible. **Previous** still steps back through the list. **Repeat track** loops the current track at the end and leaves manual skipping available.

A preconverted song can set `loopStart` in seconds at the top level of `motion.json`. With **Loop** on and the full track selected, the intro plays once. Playback then returns to that point at the end of each cycle. A custom range loops within its own boundaries. Choose **Restart** to hear the intro again.

If one musical phrase spans several dance cycles, also set `scoreDuration` (full playback length) and `motionLoop` (dance loop start) in seconds. Motion and expressions return to `motionLoop` at the last animation frame. The music completes its phrase before looping back to `loopStart`.

During playback, **Transport** replaces **Library**. Pause, seek, jump five seconds in either direction, restart, or switch tracks. Pause to step through individual frames.

Selecting another song, skipping tracks, or advancing through a playlist keeps the current set, lights, and dancers in place. Motion, music, expressions, props, and effects switch when the new track is ready. Free and fixed cameras keep their positions. A track camera follows the new song's shots. Changing stages reloads the set.

Enable **Settings → Playback shortcuts** to use the following controls. They are off by default.

| Action | Keyboard | Controller |
|---|---|---|
| Play selected track or pose | Ctrl + F5 | Hold the left stick button and press D-pad left |
| Pause or resume | Ctrl + F6 | Hold the left stick button and press D-pad up |
| Stop | Ctrl + F7 | Hold the left stick button and press D-pad down |
| Next track | Ctrl + F8 | Hold the left stick button and press D-pad right |

Close the menu before starting playback with a shortcut. Under **Settings → Playback shortcuts**, change the keyboard and controller bindings for each action. Choose “–” for a single key. Changes save automatically. Each combination can only be assigned once. After reconnecting a controller, release the shortcut buttons before pressing them again.

Shortcuts still pass through to the game. While your hunter dances, the player blocks movement keys and left stick movement to keep facial animation running. You can still move during poses.

### Free camera

**Settings → Free camera** is on by default. It takes effect when you turn off **Settings → Camera** or enable **Stages → Fixed camera**. You can toggle it during playback or while paused. Close the menu and move with the game's movement keys (WASD by default) or the left stick. Use the mouse or right stick to look around. Tilt up or down and move forward to change height. Scroll to move in or out in small steps. Release the controls to hold the shot.

During poses, the movement keys control the free camera. Turn it off to move the dancers again. Stopping playback restores the game camera.

### Camera fine-tuning and eye tracking

- Turn on **Settings → Camera**, turn off **Stages → Fixed camera**, and play a track with a camera animation. Open **Song settings → Camera fine-tuning** to adjust position, rotation, and field of view. Use **Orbit** to rotate the camera horizontally around the dancer or group by up to 180° in either direction. Pause to compare the same frame.
- **Whole song** applies to the current model and track. **Pin current shot** adds a correction on top of it. If playback moves to another shot, edits still apply to the pinned shot. Turn off **Apply edits** to compare with the original framing. **Reset layer** clears only the selected layer.
- **Settings → Slope correction** is on by default. It compensates for changes in ground height during solo playback with a song camera at the original location. Adjust gain and damping in Settings.
- Enable **Expression** before playback. On hunter models with directional SKS eye controls, **Settings → Eye tracking** defaults to **Smart follow**. The hunter looks at the camera only when the song has no usable gaze animation. You can also choose **Original only**, **Blend**, or **Always follow**. Endfield eye poses and vowels require matching shape keys on the model.

### Global and song settings

- In **Settings**, you can change speed (0.25× to 2×) and looping during playback. Changes to music, camera, expressions, and automatic contacts apply the next time you start a track.
- **Settings → Use one volume for all songs** is off by default. Turn it on to use the current track's volume for all songs. Changes in Song settings or the REFF playback bar carry over when you switch tracks. Turn it off to restore each song's saved volume.
- **Library → Song settings** controls volume, camera height and distance, camera collision, pitch, music outro, and background. Set **Keep pitch**, **Music outro**, and **Background** before starting. Other available controls stay accessible during playback.
- Under **Timing and range**, set the start and end points. An end value of 0 plays to the last frame. Music, camera, and expression tracks each have a delay. Positive values start that track later.
- **Hide UI during dances** is on by default. **Hide UI during poses** is off. You can change either while paused. Compatible REFramework builds close the menu on playback and reopen it on stop. On other builds, use your menu key.

The player saves changes under `reframework/data/WildsDanceStudio/`. Back up `Songs/` together with `settings.json` for global preferences and playback order, `song_settings.json` for track adjustments, `camera_adjust.json` for model and shot corrections, and `library.json` for favorites, recent tracks, and the playlist.

## Poses and camera controls

Clips in `Poses/` hold their first frame until you switch, stop, or playback is interrupted. Poses ignore looping and timing ranges and never advance automatically.

While holding a pose, use **Previous** or **Next**, click a row in the REFF library, or choose a different entry from the native panel’s **Dance** dropdown. Navigation follows the current category and search results. Select **Playlist** to use your own list. With shuffle on, **Next** picks a random entry and **Previous** still steps back in list order. Switching between poses keeps your position adjustments. Switching to a dance restores the original placement.

| Action | Controls |
|---|---|
| Move | Close the menu and use your movement keys (W, A, S, D by default) or the left stick. Movement follows the camera. Release to stop. A group moves together |
| Orbit | Use the mouse or right stick. **Settings → Rotate camera during poses** is on by default. You can still move with it off |
| Fine-tune | On **Transport**, adjust side, depth, and height by up to 3 meters in either direction. The buttons move in 1 cm steps |
| Recenter | **Reset position** clears offsets and aligns the controls with the current view |

Movement works with playback shortcuts disabled. Full-screen menus, text entry, and the REFramework menu suspend movement. Stopping restores normal controls. In the current scene without a track camera, use the game camera. On a stage or with a dedicated camera, you can orbit the dancers.

### Group poses

Select a pose in the library, then add performers under **Dancers**. Pick an occupied seat and open **Seat pose** to assign a pose before or during playback. Seats set to **Follow library** switch together. An assigned seat keeps its pose until you select **Follow library** again.

Use the sliders under **Dancers** to adjust facing, side and depth (±12 m each), and height (±3 m). **Reset** affects only the selected seat. Spacing moves the group closer together or farther apart. Dances use the same spacing, facing and horizontal offsets. Individual height and pose assignments apply only during poses.

## Dancers and formations

Your hunter performs solo by default. Stop playback and open **Dancers → Lineup**. Pick a numbered seat, then choose a performer from **Nearby** or **Summon**. The stage and lineup last until scripts reload.

1. **Pick performers.** The nearby list sorts by distance. Filter by category, name, or ID. The default radius is 30 meters. Select **All** to see every loaded candidate. A nearby character can occupy only one seat. Summoned models can be reused.
2. **Arrange the group.** Only occupied seats participate. Choose **Row**, **Column**, **Triangle**, or **Circle**. Adjust spacing from 0.6× to 2.5×. Use **Adjust** for individual facing and position offsets. Removing a dancer leaves other seat numbers intact.
3. **Assign motions.** The player maps each seat to the corresponding motion, cycling back to the first when there are more seats than tracks. **Unison** gives everyone track 1. Shorter tracks hold their final pose until the longest motion ends.
4. **Play.** Once the models load, the group starts together and shares playback position, speed, and looping. The formation centers on the hunter. If a performer leaves or becomes unavailable, the group stops. Choose **Solo** to keep only the selected dancer.

For multi-track dances, choose **Choreography** and **Group camera** under **Dancers**. The native panel also offers these controls in the library. The player saves both choices per song.

| Mode | Starting positions |
| --- | --- |
| Auto | Keep the original positions when all occupied tracks start at least 0.5 m apart horizontally at the hips. Manual adjustments still apply. Closer starts use your preset |
| Original | Keep the authored starting positions even for close starts. Ignore manual spacing, offsets and facing |
| Custom | Apply your formation preset while keeping separate motion tracks |
| Unison | Apply your preset and play track 1 for everyone |

Repeated tracks use your preset. With authored positions and a camera track, **Original** preserves the recorded framing, including close-ups. Choose **Frame group** to keep everyone in view. Switch between them during playback under **Song settings**.

### Nearby characters and summons

**Human NPC stand-ins** is experimental and off by default. Enable it under **Nearby** to copy loaded appearances at playback start. The NPCs continue their activities. Stand-ins perform at the hunter or on stage, stay for song changes on the same set, and disappear when you stop. Move closer and refresh if a model has not loaded. For incompatible split skeletons, turn stand-ins off to use the actual NPCs. Accessories, cloth and expressions can differ from the originals.

Human NPCs use matching ShapeKeySystem channels for that actor, falling back to native facial joints when no track maps. Outfit constraints update with the final pose.

Nearby performers include loaded NPCs, your active Palico, monsters, and wildlife. Camp cats appear under **Felyne NPC**. Entries marked **Not supported** cannot be selected.

- NPCs normally face the hunter and perform where they stand. Enable **NPC at hunter** to place a performer in a clear space at the hunter's position and temporarily hide the hunter. **Stage rotation** turns the dancer and track camera in 30° increments.
- Search **Summon** by name or ID. Check that the seat shows **(virtual)**. Summons are visual models removed when playback ends. Gait, wing, tail, and face animation depend on the skeleton. Entries marked **Add-on** require the corresponding resources.
- Quests and nearby creatures continue during performances. Dialogue, cutscenes, combat, movement, or leaving the loaded area can interrupt playback. Select a performer again if they leave and return.

## Stages and lighting

Stop playback and open **Stage**. Choose **Current scene** or one of the 11 stages below. Enable **Settings → Camera** to follow a song's camera track. Turning it off activates the free camera by default. Turn off **Free camera** as well for automatic full-body or group framing. If a song's backdrop blocks the scenery, turn off **Background** under **Song settings**.

The v1.3.4 base package does not include **Dark stage** or **Blue preview**. These stages appear at the end of the list only when the player finds all required scenery files at startup. Keep the DLLs and Lua scripts from the latest base package when installing extra assets.

Turn on **Stages → Fixed camera** to disable both the track camera and automatic following on a stage. You can switch during playback. With **Free camera** off, close the menu and use the mouse or right stick to orbit the dancers. Scroll to zoom. **Song settings** also lets you adjust camera height and distance. Turn off **Fixed camera** to restore the previous camera mode.

| Stage | Scenery and effects |
|---|---|
| White studio | Arches, warm pendants, and pale stone flooring for full-body shots |
| Nocturne | A mirror floor beneath a moving star field. Spectrum bars and fan lights follow the music. Steps send violet ripples across the floor |
| Sakura | Moonlit water, cherry branches, and a red bridge. Petals and fireflies respond to footsteps |
| Jade | Lanterns rise above the rooftops. Golden patterns bloom beneath the dancers |
| Eclipse | An orbital dock with a passing satellite, rotating fans, and blue and orange deck lights |
| Rooftop | String lights over a wooden terrace, city lights, and blue-white sparks at the dancers' feet |
| Garden | Sunset through arched windows, long shadows, and swirling green and gold leaves |
| Dollhouse | A lavender house, tea table, and teddy bears with swaying ribbons and pink stardust |
| Pumpkin Castle | Candlelit checkerboard tiles, floating pumpkins, and low orange sparks |
| Sunset Studio | A corner window, marble floor, and golden sparks under a pink sunset |
| Moonlit Garden | A white rose arch, fireflies, and silver petals drifting along a stone path |

The optional DanceStudio scenery pack adds two entries at the end of the list. **Dark stage** has a cyan ring with tick marks and a fading grid. **Blue preview** has a blue gradient with a soft central glow. Both work with or without song effects. **Effect brightness** also adjusts the ring on Dark stage.

On raised stages, the floor supports your hunter's hair, skirts, and tails when the outfit has compatible collision settings. Parts fixed to the skeleton can still clip through the floor. Stopping playback restores the original ground collision. Your hunter stays at the same position on the map throughout the performance.

All stages share lighting settings. Adjust them while playing or paused. **Scene brightness** adjusts the set and floor. **Effect brightness** controls the pendant lights and their glow in White Studio and the animated lights and footstep effects on other stages. **Dancer light** scales each dancer's key, fill and rim lights together. Brightness sliders range from 0% to 250%. Reflections depend on the game's graphics settings and camera angle.

Expand **Advanced lighting** to adjust the three lights separately. The key starts 30° to camera left and 25° above the dancer. **Key direction** ranges from −90° on the left to 90° on the right. **Key elevation** ranges from 0° to 75°. Raise the fill to brighten shaded eyes, or increase the rim to separate hair and clothing from the background. The lights follow the camera horizontally and dim where they overlap as dancers move closer. **Reset lights** restores every brightness slider to 100% and both angles to their defaults.

On **Nocturne**, **Music spectrum** follows audio delay, seeking, speed, and looping. Lowering volume to zero preserves the spectrum. If music is off or audio analysis is unavailable, **Timed lights** follows the motion timeline. Footstep ripples work independently of music.

## Link

**v1.3.4 uses the same pairing protocol as v1.2.1 through v1.3.3 and is incompatible with v1.2.0.** When upgrading from v1.2.0, both players must exit the game, update to v1.3.4, and restart. Update the scripts and `WDSLink.dll` together and install the same motions and stages on both computers.

**Link** is off by default. You can pair anywhere in the same Steam lobby. One side shows **Connecting** while the other shows **Waiting for partner**. Once connected, both players share the stage and progress of solo hunter performances. Move close enough for each hunter's model to load to see their dance.

- **Pair.** Check the hunter's identity, then select **Pair** on both sides. If you don't connect automatically, open **Manual**, select each other, and click **Connect** within 30 seconds.
- **Follow.** Once a partner starts a dance, click **Follow** to join at the current position. **Leave dance** ends your participation without stopping the leader.
- **Host a room.** Gather within 20 meters of the host. Choose a track and click **Create room**. Set up two to six seats, formation, and motion assignments. Members click **Ready**, then the host clicks **Start in 3 s**. The player preloads local motions while you wait. Members must confirm again after room changes.

Link does not transfer motion, audio, or stage files. See the [detailed Link guide in Chinese](docs/link.md) for connection states and troubleshooting.

## Troubleshooting

- **Track missing** — Check the category, folder depth, and search filters. Extract archives before importing. Put single-frame Unity clips in `Poses/`. Refresh and check the bottom of the panel for import errors.
- **No sound** — Check **Settings → Music**, song volume, and the audio file. Install `reframework/plugins/REFAudio.dll` and `reframework/data/REFAudio/REFAudio_BASS.dll` together. Restart after replacing DLLs. Other mods may still need these files if you uninstall the player.
- **Stage fails to load** — Enable loose file loading for `natives` and keep the entire `natives/STM/Art/WildsDanceStudio/` directory. Stages share meshes and textures.
- **Camera blocked or out of sync** — Enable **Camera collision** under **Song settings**, or adjust height, distance, and dancer facing. If the motion and camera durations differ by more than one second, check that the files belong to the same version before adjusting delays.
- **No facial animation** — Check that the song includes an expression track, enable **Settings → Expression**, and restart playback. Native hunter expressions use the `reframework/data/ShapeKeySystem/builtin/mhwilds/recording_catalog.json` file supplied by SKS. For shape key animation, check that SKS is loaded and that your model has matching shape keys. Supported NPCs and Palicoes use facial mappings bundled with the player and work without SKS.
- **Bent knees or shoes clipping through the floor** — During a dance, the player adjusts hip height using the dancer's leg lengths and the knee bend in each source frame to preserve crouches and raised legs. This runs automatically without UBS. Foot placement still depends on shoe calibration and ground slope.
- **Hands clip** — Enable **Settings → Auto contacts** and restart playback to reduce clipping. For Fortnite dances, the player also adjusts the spacing between approaching hands to match the dancer's arm length and hand size. Your existing dance pack works as is. If the choreography calls for overlapping hands, try turning this setting off. Loose clothing and long skirts may still clip.

Additional documentation in Chinese · [Releases](docs/releasing.md) · [Development](docs/development.md) · [Architecture](docs/architecture.md) · [Contributing](CONTRIBUTING.md)
