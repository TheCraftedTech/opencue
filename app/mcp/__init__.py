# Copyright (C) 2026 Samuel Zenker
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP-Server (Model Context Protocol): eine KI auf demselben Rechner (Claude Desktop, Claude Code ...) programmiert die laufende Show mit.

Aufbau: config.py (Einstellungen in config/mcp.json), catalog.py (welche Funktionen es gibt, Stufe und Bereich), protocol.py (JSON-RPC), service.py (eigener Port nur auf
127.0.0.1, Ausfuehrung mit Sicherung und Rueckgaengig), routes.py (Verwaltung fuer die Einstellungen), bundle.py (Datei zum Doppelklicken fuer Claude Desktop)."""
