# Ecosystem Simulator

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![Pygame](https://img.shields.io/badge/Pygame-2.0+-green.svg)

> **Play directly in your browser:**  
> **[https://ootake0914-dotcom.github.io/ecosystem-sim/](https://ootake0914-dotcom.github.io/ecosystem-sim/)**

![Ecosystem Animation](ecosystem_anim.gif)

> **Note**: This project was created by extracting the core Python simulator from the original [ESP32 Ecosystem Simulator](https://github.com/ootake0914-dotcom/esp32-ecosystem-sim) and evolving it into a highly-optimized, standalone PC version.

A highly optimized, aesthetic artificial life and ecosystem simulation written in Python. Watch an entire ecosystem evolve in real-time as creatures compete for survival, adapt through genetic evolution, and form a complex food web.

## Features

* **Real Genetic Evolution**: Entities pass down genetic traits (Speed, Immunity, Altruism) to their offspring with mutation. Natural selection occurs in real-time!
* **Optimized Spatial Hash Grid**: Uses advanced $O(1)$ local search structures instead of $O(N^2)$ iteration, allowing thousands of entities to interact smoothly without frame drops.
* **Complex 5-Tier Ecosystem**: Includes Plants, Herbivores, Carnivores, Apex Predators, and Decomposers interacting with Spores (diseases) and Garbage (decaying matter).
* **Rich Visuals**: Features a neon, minimalist aesthetic with dynamic glowing tails and smooth animations powered by Pygame.

## Installation

1. Ensure you have Python 3.9+ installed.
2. Clone this repository.
3. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## How to Run

Execute the main Pygame simulation:

```bash
python main.py
```

## Running in the Browser (WebAssembly)

This project is fully compatible with [pygbag](https://pypi.org/project/pygbag/), allowing you to run it directly in a web browser!

1. Install pygbag:
   ```bash
   pip install pygbag
   ```
2. Build and serve the web version:
   ```bash
   pygbag .
   ```
3. Open the provided `localhost` link in your browser to watch the simulation run on the web!

## Architecture

* `sim.py`: Contains the core headless simulation logic, including the `SpatialHashGrid` and entity logic (`Herbivore`, `Carnivore`, etc.).
* `sim_pygame.py`: Handles rendering, inputs, particle effects, and the Pygame application loop.

## License
MIT
