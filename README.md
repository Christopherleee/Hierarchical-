# Hierarchical-

This repo now ships a **unified 4-model Roblox architecture** for Shardforge Frontier.

## Unified model (all four combined)

1. **Action Loop Model**
   - Harvest nodes, buy upgrades, prestige reset.
2. **Progression + Persistence Model**
   - Server-authoritative progression math and DataStore-backed profiles.
3. **Content + Rewards Model**
   - Achievement milestones and unlockable reward catalog pipeline.
4. **Resilience + Recovery Model**
   - Runtime watchdog reconciliation + client recovery/resync controller.

These are orchestrated by `UnifiedModelService` so each gameplay event runs through one shared integration layer.

## Key files

- `ReplicatedStorage/Shared/Config/UnifiedModelConfig.lua`
- `ServerScriptService/Server/Services/UnifiedModelService.lua`
- `ServerScriptService/Server/MainGameManager.lua`

## Launch in Roblox Studio (see it working)

1. Open your place and ensure this repo’s script tree is mirrored in Explorer.
2. In **Game Settings → Security**, enable **Studio Access to API Services**.
3. Press **Play**.
4. Validate the unified stack:
   - Default crystal nodes spawn if none exist.
   - Harvest loop works (`E` / interact button).
   - Upgrades + passive income update in HUD.
   - Achievements trigger reward notifications.
   - Leave and rejoin: data persists.
   - Let session run; recovery loop requests resync if snapshots go stale.

## Runtime verification checklist

- Remote events present: `RequestAction`, `DataSnapshot`, `Toast`, `RewardEvent`.
- Player receives welcome + achievement/reward toasts.
- `PrestigeLabel` shows achievement/unlock counters.
- No hard lock when nodes desync; watchdog restores active state.

If you want, next step is I can add a **RuntimeBootstrap diagnostics panel** (server + client) so you can watch health status, snapshot age, node drift fixes, and achievement evaluations live while testing.
