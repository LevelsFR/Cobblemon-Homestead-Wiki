# Cobblemon Homestead Wiki

Public player documentation for Cobblemon Homestead. The site is served from `docs/` with GitHub Pages.

- [English](docs/en/index.html)
- [Français](docs/fr/index.html)
- [Wiki 6.4 coverage and verification](WIKI-6.4-CHECKLIST.md)

The station illustrations are isometric PNG renders of the mod's block models and textures. Original mod assets remain the property of LevelsFR. No mod source or binaries are included.

The renderer uses a depth buffer and handles element rotations and cutout textures. To regenerate the images from a local mod asset directory, run

```sh
python tools/render_stations.py --assets PATH_TO_cobblemonhomestead --output docs/images
```

The render uses approximate face lighting. Compare the results with the in-game models when updating assets.

Edit the corresponding HTML pages in both languages when updating gameplay. Check links and illustrations before publishing.
