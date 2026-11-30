"""Fusion API helper library. NOT imported normally: Fusion scripts can't import local files, so
`fusion/client.py script --lib` (or run_steps) prepends these modules, in order, to your script.
Units: every helper takes and returns MILLIMETRES (the Fusion API itself is in cm and radians)."""
