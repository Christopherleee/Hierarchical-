local ReplicatedStorage = game:GetService("ReplicatedStorage")

local GameConfig = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("Config"):WaitForChild("GameConfig"))

local ProgressionService = {}
ProgressionService.__index = ProgressionService

local RNG = Random.new()

local function roundNumber(value)
	return math.floor(value + 0.5)
end

function ProgressionService:GetXPNeededForLevel(level)
	local l = math.max(1, level)
	return 50 + ((l - 1) * 25) + (((l - 1) * (l - 1)) * 5)
end

function ProgressionService:GetPrestigeMultiplier(prestige)
	return 1 + ((prestige or 0) * GameConfig.Prestige.BaseMultiplierGain)
end

function ProgressionService:GetUpgradeLevel(data, upgradeId)
	local config = GameConfig.Upgrades[upgradeId]
	if not config then
		return 0
	end

	local current = data.Upgrades[upgradeId]
	if current == nil then
		return config.MinLevel or 0
	end

	return current
end

function ProgressionService:GetUpgradeCost(upgradeId, currentLevel)
	local config = GameConfig.Upgrades[upgradeId]
	if not config then
		return math.huge
	end

	return roundNumber(config.BaseCost * (config.CostMultiplier ^ currentLevel))
end

function ProgressionService:CanBuyUpgrade(data, upgradeId)
	local config = GameConfig.Upgrades[upgradeId]
	if not config then
		return false, "UnknownUpgrade", 0
	end

	local currentLevel = self:GetUpgradeLevel(data, upgradeId)
	if currentLevel >= config.MaxLevel then
		return false, "MaxLevel", 0
	end

	local cost = self:GetUpgradeCost(upgradeId, currentLevel)
	if data.Shards < cost then
		return false, "NotEnoughShards", cost
	end

	return true, "OK", cost
end

function ProgressionService:ApplyUpgrade(data, upgradeId)
	local canBuy, reason, cost = self:CanBuyUpgrade(data, upgradeId)
	if not canBuy then
		return false, reason, cost
	end

	data.Shards -= cost
	data.Upgrades[upgradeId] = self:GetUpgradeLevel(data, upgradeId) + 1

	return true, "OK", cost
end

function ProgressionService:GetHarvestReward(data, tier)
	local tierData = GameConfig.NodeTiers[tier] or GameConfig.NodeTiers[1]
	local toolLevel = self:GetUpgradeLevel(data, "Tool")
	local toolMultiplier = 1 + ((math.max(1, toolLevel) - 1) * GameConfig.Upgrades.Tool.BonusPerLevel)
	local prestigeMultiplier = self:GetPrestigeMultiplier(data.Prestige)

	return math.max(1, roundNumber(tierData.BaseReward * toolMultiplier * prestigeMultiplier))
end

function ProgressionService:GetHarvestXP(data, tier)
	local tierData = GameConfig.NodeTiers[tier] or GameConfig.NodeTiers[1]
	local prestigeXPBonus = 1 + ((data.Prestige or 0) * 0.05)
	return math.max(1, roundNumber(tierData.BaseXP * prestigeXPBonus))
end

function ProgressionService:RollCrit(data)
	local critLevel = self:GetUpgradeLevel(data, "Crit")
	if critLevel <= 0 then
		return false
	end

	local chance = math.clamp(
		critLevel * GameConfig.Upgrades.Crit.CritChancePerLevel,
		0,
		GameConfig.Upgrades.Crit.MaxCritChance
	)

	return RNG:NextNumber() < chance
end

function ProgressionService:GetPassiveIncomePerSecond(data)
	local droneLevel = self:GetUpgradeLevel(data, "Drone")
	if droneLevel <= 0 then
		return 0
	end

	local droneConfig = GameConfig.Upgrades.Drone
	local base = droneLevel * droneConfig.BasePassivePerLevel
	local scaling = 1 + ((droneLevel - 1) * droneConfig.PassiveScalePerLevel)
	local prestigeMultiplier = self:GetPrestigeMultiplier(data.Prestige)

	return math.max(0, roundNumber(base * scaling * prestigeMultiplier))
end

function ProgressionService:ApplyXP(data, xpAmount)
	local levelsGained = 0
	data.XP += xpAmount

	while true do
		local needed = self:GetXPNeededForLevel(data.Level)
		if data.XP < needed then
			break
		end

		data.XP -= needed
		data.Level += 1
		levelsGained += 1
	end

	return levelsGained
end

function ProgressionService:CanPrestige(data)
	if data.Level < GameConfig.Prestige.RequiredLevel then
		return false, "LevelTooLow"
	end

	if data.Shards < GameConfig.Prestige.RequiredShards then
		return false, "NotEnoughShards"
	end

	return true, "OK"
end

function ProgressionService:ApplyPrestige(data)
	local canPrestige, reason = self:CanPrestige(data)
	if not canPrestige then
		return false, reason
	end

	data.Prestige += 1
	data.Shards = 0
	data.Level = 1
	data.XP = 0
	data.Upgrades.Tool = GameConfig.Upgrades.Tool.MinLevel
	data.Upgrades.Drone = GameConfig.Upgrades.Drone.MinLevel
	data.Upgrades.Crit = GameConfig.Upgrades.Crit.MinLevel

	return true, "OK"
end


function ProgressionService:GetUnlockedCount(dict)
	if type(dict) ~= "table" then
		return 0
	end

	local count = 0
	for _, unlocked in pairs(dict) do
		if unlocked then
			count += 1
		end
	end

	return count
end

function ProgressionService:CreatePublicState(data)
	return {
		Shards = data.Shards,
		Level = data.Level,
		XP = data.XP,
		XPNeeded = self:GetXPNeededForLevel(data.Level),
		Prestige = data.Prestige,
		GainMultiplier = self:GetPrestigeMultiplier(data.Prestige),
		PassiveIncomePerSecond = self:GetPassiveIncomePerSecond(data),
		Upgrades = {
			Tool = self:GetUpgradeLevel(data, "Tool"),
			Drone = self:GetUpgradeLevel(data, "Drone"),
			Crit = self:GetUpgradeLevel(data, "Crit"),
		},
		UpgradeCosts = {
			Tool = self:GetUpgradeCost("Tool", self:GetUpgradeLevel(data, "Tool")),
			Drone = self:GetUpgradeCost("Drone", self:GetUpgradeLevel(data, "Drone")),
			Crit = self:GetUpgradeCost("Crit", self:GetUpgradeLevel(data, "Crit")),
		},
		CanPrestige = self:CanPrestige(data),
		PrestigeRequirements = {
			Level = GameConfig.Prestige.RequiredLevel,
			Shards = GameConfig.Prestige.RequiredShards,
			NextMultiplier = self:GetPrestigeMultiplier((data.Prestige or 0) + 1),
		},
		AchievementCount = self:GetUnlockedCount(data.Achievements),
		UnlockCount = self:GetUnlockedCount(data.Unlocks),
		Stats = {
			TotalHarvests = data.Stats.TotalHarvests,
			TotalShardsEarned = data.Stats.TotalShardsEarned,
			TotalCrits = data.Stats.TotalCrits or 0,
			TimePlayedSeconds = data.Stats.TimePlayedSeconds,
		},
	}
end

return setmetatable({}, ProgressionService)
