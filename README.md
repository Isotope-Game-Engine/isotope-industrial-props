# Industrial props for Isotope

43 props for the [Isotope](https://github.com/Redouane64/Isotop) engine: crates, barrels, machines, warning signs, and things for offices and labs. They are made from NVIDIA's SimReady Assets, and each stays within the engine's limits.

![The hall with all props](pictures/hall.png)

## Use them

    isotope-editor install-package --folder my-game --package https://github.com/Isotope-Game-Engine/isotope-industrial-props --version 1.0.0

Then place them with the tool **Model** in the editor, or with a line in a map:

    model props/crate at 2 1 0  turn 30

[CREDITS.md](CREDITS.md) lists all names. The map `maps/start.map` shows every prop.

- The origin is on the floor, below the middle. Things for a wall have it in the middle of their back, and the ceiling lamp at its top.
- The front looks along -Y.
- Doors, wheels and fans don't move, and windows are not see-through.
- Lamps don't shine by themselves. Put a `light` beside them.

## License

CC BY 4.0, which is not the license of the engine. If you share a game with these props, keep the credit to NVIDIA. An exported game does so in its `LICENSES.txt`.

## Make more

`tools/convert.py` makes one model from a downloaded asset, and explains its inputs at the top. `tools/props.txt` has the values of each prop here. In the extinguisher, the maker's name was painted over in the picture first.
