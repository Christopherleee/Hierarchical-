local ReplicatedStorage = game:GetService("ReplicatedStorage")

local UnifiedModelService = {}
UnifiedModelService.__index = UnifiedModelService

local Shared = ReplicatedStorage:WaitForChild("Shared")
local ConfigFolder = Shared:WaitForChild("Config")
local UnifiedModelConfig = require(ConfigFolder:WaitForChild("UnifiedModelConfig"))

function UnifiedModelService:Init(deps)
	self.Deps = deps
	self.Config = UnifiedModelConfig
end

function UnifiedModelService:MutateReconciled(player, mutator)
	return self.Deps.PlayerDataManager:Mutate(player, function(data)
		self.Deps.StateReconciler:ReconcilePlayerData(data, self.Deps.GameConfig.DefaultData)
		mutator(data)
	end)
end

function UnifiedModelService:ProcessAchievements(player, triggerName)
	local unlockedAchievements = {}
	local unlockedRewards = {}

	local success = self:MutateReconciled(player, function(data)
		unlockedAchievements, unlockedRewards = self.Deps.AchievementService:Evaluate(data)
	end)

	if not success then
		return
	end

	for _, achievement in ipairs(unlockedAchievements) do
		self.Deps.SendToast(player, ("Achievement: %s"):format(achievement.DisplayName), "Success")
	end

	if #unlockedRewards > 0 then
		self.Deps.RewardEvent:FireClient(player, {
			trigger = triggerName,
			rewards = unlockedRewards,
		})

		for _, reward in ipairs(unlockedRewards) do
			self.Deps.SendToast(player, ("Unlocked: %s"):format(reward.DisplayName), "Success")
		end

		self.Deps.PushSnapshot(player)
	end
end

function UnifiedModelService:OnPlayerLoaded(player)
	self:MutateReconciled(player, function(_data)
		-- Reconcile-only mutation for schema healing.
	end)

	self.Deps.PushSnapshot(player)
	self.Deps.SendToast(player, "Welcome to Shardforge Frontier.", "Info")
	self:ProcessAchievements(player, "Join")
end

function UnifiedModelService:OnPassiveTick(player, passiveIncome)
	local success = self:MutateReconciled(player, function(data)
		data.Stats.TimePlayedSeconds += self.Deps.GameConfig.PassivePayoutInterval

		if passiveIncome > 0 then
			data.Shards += passiveIncome
			data.Stats.TotalShardsEarned += passiveIncome
		end
	end)

	if success and passiveIncome > 0 then
		self.Deps.PushSnapshot(player)
		self:ProcessAchievements(player, "PassiveIncome")
	end
end

return setmetatable({}, UnifiedModelService)
