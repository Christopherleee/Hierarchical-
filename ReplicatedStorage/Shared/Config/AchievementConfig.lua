local AchievementConfig = {}

AchievementConfig.Definitions = {
	FirstAscension = {
		DisplayName = "First Ascension",
		Description = "Ascend once.",
		ConditionType = "PrestigeAtLeast",
		Target = 1,
		Rewards = { "Title_Ascendant", "Aura_CelestialGlow" },
	},
	HundredHarvests = {
		DisplayName = "Hundred-Hand Harvester",
		Description = "Complete 100 harvests.",
		ConditionType = "TotalHarvestsAtLeast",
		Target = 100,
		Rewards = { "Weapon_VoidExtractor" },
	},
	CritStorm = {
		DisplayName = "Crit Storm",
		Description = "Land 25 critical harvests.",
		ConditionType = "TotalCritsAtLeast",
		Target = 25,
		Rewards = { "Companion_BlackstarDrone" },
	},
	LevelTwenty = {
		DisplayName = "Forge Veteran",
		Description = "Reach Level 20.",
		ConditionType = "LevelAtLeast",
		Target = 20,
		Rewards = { "Title_Nodebreaker" },
	},
	ShardMillionaire = {
		DisplayName = "Shard Millionaire",
		Description = "Earn 10,000 total shards.",
		ConditionType = "TotalShardsEarnedAtLeast",
		Target = 10000,
		Rewards = { "Cosmetic_NebulaWings" },
	},
}

return AchievementConfig
