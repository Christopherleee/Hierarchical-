local GameConfig = {}

GameConfig.DataStoreName = "ShardforgeFrontier_v1"
GameConfig.SchemaVersion = 2

GameConfig.AutoSaveInterval = 60
GameConfig.SaveRetryCount = 5
GameConfig.SaveRetryDelay = 2

GameConfig.ActionMinInterval = 0.12
GameConfig.HarvestRequestCooldown = 0.55
GameConfig.HarvestRange = 18
GameConfig.PassivePayoutInterval = 1
GameConfig.ReconcileInterval = 6
GameConfig.MaxNodeBusyDrift = 6
GameConfig.ClientSnapshotTimeout = 8

GameConfig.DefaultData = {
	SchemaVersion = GameConfig.SchemaVersion,
	Shards = 0,
	Level = 1,
	XP = 0,
	Prestige = 0,
	Upgrades = {
		Tool = 1,
		Drone = 0,
		Crit = 0,
	},
	Achievements = {},
	Unlocks = {},
	Stats = {
		TotalHarvests = 0,
		TotalCrits = 0,
		TotalShardsEarned = 0,
		TimePlayedSeconds = 0,
	},
	Settings = {
		MusicEnabled = true,
	},
	LastSeen = 0,
}

GameConfig.NodeTiers = {
	[1] = { BaseReward = 8, BaseXP = 6, RespawnTime = 5 },
	[2] = { BaseReward = 18, BaseXP = 12, RespawnTime = 8 },
	[3] = { BaseReward = 40, BaseXP = 25, RespawnTime = 12 },
}

GameConfig.Upgrades = {
	Tool = {
		DisplayName = "Extractor",
		MinLevel = 1,
		MaxLevel = 50,
		BaseCost = 50,
		CostMultiplier = 1.65,
		BonusPerLevel = 0.22,
	},
	Drone = {
		DisplayName = "Drone Bay",
		MinLevel = 0,
		MaxLevel = 50,
		BaseCost = 125,
		CostMultiplier = 1.85,
		BasePassivePerLevel = 3,
		PassiveScalePerLevel = 0.14,
	},
	Crit = {
		DisplayName = "Overcharge",
		MinLevel = 0,
		MaxLevel = 25,
		BaseCost = 225,
		CostMultiplier = 1.90,
		CritChancePerLevel = 0.05,
		MaxCritChance = 0.50,
	},
}

GameConfig.Prestige = {
	RequiredLevel = 20,
	RequiredShards = 5000,
	BaseMultiplierGain = 0.25,
}

return GameConfig
