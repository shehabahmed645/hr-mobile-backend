# Example plugin (ignored because it starts with _)
# Rename to example_plugin.py to enable.

def register(main_window):
    # You can add actions, buttons, dialogs, etc.
    # Keep it safe: catch exceptions inside plugin code.
    print('Example plugin loaded')
