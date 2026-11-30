# sourced by the bin/ wrappers: picks a python (3.9+ is enough; the core and client use only the stdlib)
cfm_root() { cd "$(dirname "${BASH_SOURCE[1]}")/.." && pwd; }
cfm_python() { command -v python3 || command -v python; }
