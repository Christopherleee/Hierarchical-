local UnifiedModelConfig = {}

UnifiedModelConfig.Models = {
	ActionLoop = {
		Enabled = true,
		Description = "Harvest, upgrades, prestige core loop",
	},
	ProgressionAndPersistence = {
		Enabled = true,
		Description = "Server-authoritative stats + DataStore persistence",
	},
	ContentAndRewards = {
		Enabled = true,
		Description = "Achievements and unlock reward pipeline",
	},
	ResilienceAndRecovery = {
		Enabled = true,
		Description = "Runtime watchdog, reconciliation, and client resync",
	},
}

UnifiedModelConfig.LaunchChecklist = {
	"Enable Studio Access to API Services",
	"Play with at least one test player",
	"Harvest default crystals and buy upgrades",
	"Confirm reward toasts fire for achievement unlocks",
	"Leave and rejoin to verify persistence",
}

return UnifiedModelConfig
