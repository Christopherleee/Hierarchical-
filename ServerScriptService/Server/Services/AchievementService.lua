local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local Config = Shared:WaitForChild("Config")

local AchievementConfig = require(Config:WaitForChild("AchievementConfig"))
local RewardCatalog = require(Config:WaitForChild("RewardCatalog"))

local AchievementService = {}
AchievementService.__index = AchievementService

local function ensurePlayerTables(data)
	data.Achievements = data.Achievements or {}
	data.Unlocks = data.Unlocks or {}
	data.Stats = data.Stats or {}
	data.Stats.TotalCrits = data.Stats.TotalCrits or 0
end

local function conditionMet(data, definition)
	local conditionType = definition.ConditionType
	local target = definition.Target or 0

	if conditionType == "PrestigeAtLeast" then
		return (data.Prestige or 0) >= target
	elseif conditionType == "TotalHarvestsAtLeast" then
		return (data.Stats.TotalHarvests or 0) >= target
	elseif conditionType == "TotalCritsAtLeast" then
		return (data.Stats.TotalCrits or 0) >= target
	elseif conditionType == "LevelAtLeast" then
		return (data.Level or 1) >= target
	elseif conditionType == "TotalShardsEarnedAtLeast" then
		return (data.Stats.TotalShardsEarned or 0) >= target
	end

	return false
end

function AchievementService:Evaluate(data)
	ensurePlayerTables(data)

	local unlockedAchievements = {}
	local unlockedRewards = {}

	for achievementId, definition in pairs(AchievementConfig.Definitions) do
		if not data.Achievements[achievementId] and conditionMet(data, definition) then
			data.Achievements[achievementId] = true
			table.insert(unlockedAchievements, {
				Id = achievementId,
				DisplayName = definition.DisplayName,
			})

			for _, rewardId in ipairs(definition.Rewards or {}) do
				if not data.Unlocks[rewardId] then
					data.Unlocks[rewardId] = true
					local rewardDetails = RewardCatalog.Rewards[rewardId]
					table.insert(unlockedRewards, {
						Id = rewardId,
						DisplayName = rewardDetails and rewardDetails.DisplayName or rewardId,
						Type = rewardDetails and rewardDetails.Type or "Unknown",
					})
				end
			end
		end
	end

	return unlockedAchievements, unlockedRewards
end

return setmetatable({}, AchievementService)
