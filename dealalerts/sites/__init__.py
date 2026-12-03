"""
Stores on platforms with no shared reader. Each module reads its own site's
pages and defines STORE, an object with scan(session, args); stores.yml
names the module (platform: custom, module: smokeinn) and supplies the
name, deal rules, timing and history file.
"""
