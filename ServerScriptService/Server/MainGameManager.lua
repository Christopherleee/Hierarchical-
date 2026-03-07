local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Workspace = game:GetService("Workspace")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local ConfigFolder = Shared:WaitForChild("Config")

local GameConfig = require(ConfigFolder:WaitForChild("GameConfig"))
local ProgressionService = require(script.Parent:WaitForChild("Services"):WaitForChild("ProgressionService"))
local PlayerDataManager = require(script.Parent:WaitForChild("Services"):WaitForChild("PlayerDataManager"))
local AchievementService = require(script.Parent:WaitForChild("Services"):WaitForChild("AchievementService"))
local StateReconciler = require(script.Parent:WaitForChild("Services"):WaitForChild("StateReconciler"))
local RuntimeWatchdogService = require(script.Parent:WaitForChild("Services"):WaitForChild("RuntimeWatchdogService"))
local UnifiedModelService = require(script.Parent:WaitForChild("Services"):WaitForChild("UnifiedModelService"))

PlayerDataManager:Init()

local RemotesFolder = Shared:FindFirstChild("Remotes")
if not RemotesFolder then
	RemotesFolder = Instance.new("Folder")
	RemotesFolder.Name = "Remotes"
	RemotesFolder.Parent = Shared
end

local function ensureRemoteEvent(name)
	local remote = RemotesFolder:FindFirstChild(name)
	if remote and remote:IsA("RemoteEvent") then
		return remote
	end

	remote = Instance.new("RemoteEvent")
	remote.Name = name
	remote.Parent = RemotesFolder
	return remote
end

local RequestAction = ensureRemoteEvent("RequestAction")
local DataSnapshot = ensureRemoteEvent("DataSnapshot")
local Toast = ensureRemoteEvent("Toast")
local RewardEvent = ensureRemoteEvent("RewardEvent")

local ResourceNodesFolder = Workspace:FindFirstChild("ResourceNodes")
if not ResourceNodesFolder then
	ResourceNodesFolder = Instance.new("Folder")
	ResourceNodesFolder.Name = "ResourceNodes"
	ResourceNodesFolder.Parent = Workspace
end

local function createDefaultNode(index, position, tier)
	local node = Instance.new("Part")
	node.Name = ("Crystal_%02d"):format(index)
	node.Size = Vector3.new(4, 6, 4)
	node.Shape = Enum.PartType.Block
	node.Anchored = true
	node.Color = Color3.fromRGB(110, 210, 255)
	node.Material = Enum.Material.Neon
	node.TopSurface = Enum.SurfaceType.Smooth
	node.BottomSurface = Enum.SurfaceType.Smooth
	node.Position = position
	node:SetAttribute("NodeId", node.Name)
	node:SetAttribute("Tier", tier)
	node:SetAttribute("RespawnTime", GameConfig.NodeTiers[tier].RespawnTime)
	node:SetAttribute("Active", true)
	node.Parent = ResourceNodesFolder
	return node
end

local function ensureDefaultNodes()
	local existingNodes = 0
	for _, child in ipairs(ResourceNodesFolder:GetChildren()) do
		if child:IsA("BasePart") then
			existingNodes += 1
		end
	end

	if existingNodes > 0 then
		return
	end

	local spawnLocation = Workspace:FindFirstChildWhichIsA("SpawnLocation")
	local spawnPosition = spawnLocation and spawnLocation.Position or Vector3.new(0, 3, 0)
	local offsetDistance = 16

	createDefaultNode(1, spawnPosition + Vector3.new(offsetDistance, 0, 0), 1)
	createDefaultNode(2, spawnPosition + Vector3.new(-offsetDistance, 0, 0), 1)
	createDefaultNode(3, spawnPosition + Vector3.new(0, 0, offsetDistance), 2)
	createDefaultNode(4, spawnPosition + Vector3.new(0, 0, -offsetDistance), 3)
end

ensureDefaultNodes()

local Nodes = {}
local RateLimits = {}

local function sendToast(player, message, kind)
	Toast:FireClient(player, {
		message = message,
		kind = kind or "Info",
	})
end

local function pushSnapshot(player)
	local data = PlayerDataManager:GetData(player)
	if not data then
		return
	end

	DataSnapshot:FireClient(player, ProgressionService:CreatePublicState(data))
end

local function pushSnapshotsForAll()
	for _, player in ipairs(Players:GetPlayers()) do
		if PlayerDataManager:IsLoaded(player) then
			pushSnapshot(player)
		end
	end
end

UnifiedModelService:Init({
	PlayerDataManager = PlayerDataManager,
	StateReconciler = StateReconciler,
	AchievementService = AchievementService,
	GameConfig = GameConfig,
	RewardEvent = RewardEvent,
	PushSnapshot = pushSnapshot,
	SendToast = sendToast,
})

local function isRateLimited(player, key, interval)
	local userBucket = RateLimits[player.UserId]
	if not userBucket then
		userBucket = {}
		RateLimits[player.UserId] = userBucket
	end

	local now = os.clock()
	local previous = userBucket[key] or 0

	if now - previous < interval then
		return true
	end

	userBucket[key] = now
	return false
end

local function setNodeActive(nodeId, isActive)
	local node = Nodes[nodeId]
	if not node or not node.Part or not node.Part.Parent then
		return
	end

	node.Part:SetAttribute("Active", isActive)
	node.Part.CanCollide = isActive
	node.Part.Transparency = isActive and node.OriginalTransparency or 0.65
	node.Part.Material = isActive and node.OriginalMaterial or Enum.Material.SmoothPlastic
	node.LastStateChange = os.clock()
end

local function registerNode(instance)
	if not instance:IsA("BasePart") then
		return
	end

	local nodeId = instance:GetAttribute("NodeId")
	if type(nodeId) ~= "string" or nodeId == "" then
		nodeId = instance.Name
		instance:SetAttribute("NodeId", nodeId)
	end

	local tier = tonumber(instance:GetAttribute("Tier")) or 1
	if not GameConfig.NodeTiers[tier] then
		tier = 1
		instance:SetAttribute("Tier", 1)
	end

	local respawnTime = tonumber(instance:GetAttribute("RespawnTime")) or GameConfig.NodeTiers[tier].RespawnTime
	instance:SetAttribute("RespawnTime", respawnTime)

	if instance:GetAttribute("Active") == nil then
		instance:SetAttribute("Active", true)
	end

	Nodes[nodeId] = {
		Part = instance,
		Tier = tier,
		RespawnTime = respawnTime,
		Busy = false,
		LastStateChange = os.clock(),
		OriginalTransparency = instance.Transparency,
		OriginalMaterial = instance.Material,
	}

	setNodeActive(nodeId, instance:GetAttribute("Active") ~= false)
end

local function unregisterNode(instance)
	local nodeId = instance:GetAttribute("NodeId")
	if type(nodeId) == "string" then
		Nodes[nodeId] = nil
	end
end

for _, child in ipairs(ResourceNodesFolder:GetChildren()) do
	registerNode(child)
end

ResourceNodesFolder.ChildAdded:Connect(registerNode)
ResourceNodesFolder.ChildRemoved:Connect(unregisterNode)

local function getRootPart(player)
	local character = player.Character
	if not character then
		return nil
	end

	local humanoid = character:FindFirstChildOfClass("Humanoid")
	if not humanoid or humanoid.Health <= 0 then
		return nil
	end

	return character:FindFirstChild("HumanoidRootPart")
end

local function handleHarvest(player, payload)
	if isRateLimited(player, "HarvestNode", GameConfig.HarvestRequestCooldown) then
		return
	end

	local nodeId = payload.nodeId
	if type(nodeId) ~= "string" or #nodeId > 64 then
		return
	end

	local node = Nodes[nodeId]
	if not node or node.Busy or not node.Part or not node.Part.Parent then
		return
	end

	if node.Part:GetAttribute("Active") == false then
		return
	end

	local root = getRootPart(player)
	if not root then
		return
	end

	local distance = (root.Position - node.Part.Position).Magnitude
	if distance > GameConfig.HarvestRange then
		return
	end

	node.Busy = true
	node.LastStateChange = os.clock()
	setNodeActive(nodeId, false)

	local reward = 0
	local gainedXP = 0
	local levelsGained = 0
	local wasCrit = false

	local success = UnifiedModelService:MutateReconciled(player, function(data)
		reward = ProgressionService:GetHarvestReward(data, node.Tier)
		gainedXP = ProgressionService:GetHarvestXP(data, node.Tier)
		wasCrit = ProgressionService:RollCrit(data)

		if wasCrit then
			reward *= 2
			data.Stats.TotalCrits = (data.Stats.TotalCrits or 0) + 1
		end

		data.Shards += reward
		data.Stats.TotalHarvests += 1
		data.Stats.TotalShardsEarned += reward
		levelsGained = ProgressionService:ApplyXP(data, gainedXP)
	end)

	if not success then
		node.Busy = false
		node.LastStateChange = os.clock()
		setNodeActive(nodeId, true)
		sendToast(player, "Harvest failed. Try again.", "Error")
		return
	end

	pushSnapshot(player)

	if wasCrit then
		sendToast(player, ("CRIT! +%d Shards"):format(reward), "Success")
	end

	if levelsGained > 0 then
		local data = PlayerDataManager:GetData(player)
		if data then
			sendToast(player, ("Level up! You are now Level %d"):format(data.Level), "Success")
		end
	end

	UnifiedModelService:ProcessAchievements(player, "Harvest")

	task.delay(node.RespawnTime, function()
		local currentNode = Nodes[nodeId]
		if currentNode and currentNode.Part and currentNode.Part.Parent then
			currentNode.Busy = false
			currentNode.LastStateChange = os.clock()
			setNodeActive(nodeId, true)
		end
	end)
end

local function handleUpgradePurchase(player, payload)
	local upgradeId = payload.upgradeId
	if type(upgradeId) ~= "string" or not GameConfig.Upgrades[upgradeId] then
		return
	end

	local data = PlayerDataManager:GetData(player)
	if not data then
		return
	end

	local canBuy, reason, cost = ProgressionService:CanBuyUpgrade(data, upgradeId)
	if not canBuy then
		if reason == "MaxLevel" then
			sendToast(player, "That upgrade is already maxed.", "Error")
		elseif reason == "NotEnoughShards" then
			sendToast(player, ("Need %d Shards."):format(cost), "Error")
		end
		return
	end

	local applySuccess = UnifiedModelService:MutateReconciled(player, function(mutableData)
		local ok = ProgressionService:ApplyUpgrade(mutableData, upgradeId)
		if not ok then
			error("Upgrade validation failed during mutation.")
		end
	end)

	if not applySuccess then
		sendToast(player, "Upgrade failed.", "Error")
		return
	end

	pushSnapshot(player)
	sendToast(player, ("%s upgraded."):format(GameConfig.Upgrades[upgradeId].DisplayName), "Success")
	UnifiedModelService:ProcessAchievements(player, "Upgrade")
end

local function handlePrestige(player)
	local data = PlayerDataManager:GetData(player)
	if not data then
		return
	end

	local canPrestige, reason = ProgressionService:CanPrestige(data)
	if not canPrestige then
		if reason == "LevelTooLow" then
			sendToast(player, ("Reach Level %d first."):format(GameConfig.Prestige.RequiredLevel), "Error")
		elseif reason == "NotEnoughShards" then
			sendToast(player, ("Need %d Shards to Ascend."):format(GameConfig.Prestige.RequiredShards), "Error")
		end
		return
	end

	local prestigeSuccess = UnifiedModelService:MutateReconciled(player, function(mutableData)
		local ok = ProgressionService:ApplyPrestige(mutableData)
		if not ok then
			error("Prestige validation failed during mutation.")
		end
	end)

	if not prestigeSuccess then
		sendToast(player, "Ascension failed.", "Error")
		return
	end

	pushSnapshot(player)
	local newData = PlayerDataManager:GetData(player)
	sendToast(player, ("Ascended! Multiplier is now x%.2f"):format(ProgressionService:GetPrestigeMultiplier(newData.Prestige)), "Success")
	UnifiedModelService:ProcessAchievements(player, "Prestige")
end

local function handleRequestResync(player)
	pushSnapshot(player)
	sendToast(player, "State synchronized.", "Info")
end

RequestAction.OnServerEvent:Connect(function(player, actionName, payload)
	if type(actionName) ~= "string" then
		return
	end

	if type(payload) ~= "table" then
		payload = {}
	end

	if not PlayerDataManager:IsLoaded(player) then
		return
	end

	if isRateLimited(player, "__ANY__", GameConfig.ActionMinInterval) then
		return
	end

	if actionName == "HarvestNode" then
		handleHarvest(player, payload)
	elseif actionName == "BuyUpgrade" then
		handleUpgradePurchase(player, payload)
	elseif actionName == "Prestige" then
		handlePrestige(player)
	elseif actionName == "RequestResync" then
		handleRequestResync(player)
	end
end)

local function onPlayerAdded(player)
	local loaded, err = PlayerDataManager:LoadProfileAsync(player)
	if not loaded then
		player:Kick("Your data failed to load. Please rejoin.")
		warn(("Data load failure for %s: %s"):format(player.Name, tostring(err)))
		return
	end

	UnifiedModelService:OnPlayerLoaded(player)
end

local function onPlayerRemoving(player)
	RateLimits[player.UserId] = nil
	PlayerDataManager:ReleaseProfile(player, "PlayerRemoving")
end

Players.PlayerAdded:Connect(onPlayerAdded)
Players.PlayerRemoving:Connect(onPlayerRemoving)

for _, player in ipairs(Players:GetPlayers()) do
	task.spawn(onPlayerAdded, player)
end

task.spawn(function()
	while true do
		task.wait(GameConfig.PassivePayoutInterval)

		for _, player in ipairs(Players:GetPlayers()) do
			local data = PlayerDataManager:GetData(player)
			if data then
				local passiveIncome = ProgressionService:GetPassiveIncomePerSecond(data)
				UnifiedModelService:OnPassiveTick(player, passiveIncome)
			end
		end
	end
end)

RuntimeWatchdogService:Init({
	IntervalSeconds = GameConfig.ReconcileInterval,
	Nodes = Nodes,
	SetNodeActive = setNodeActive,
	EnsureDefaultNodes = ensureDefaultNodes,
	StateReconciler = StateReconciler,
	PushSnapshot = pushSnapshot,
	IsPlayerLoaded = function(player)
		return PlayerDataManager:IsLoaded(player)
	end,
})

-- Keep this available for manual runtime reconciliation hooks.
StateReconciler:ReconcileNodes(Nodes, setNodeActive)
pushSnapshotsForAll()

game:BindToClose(function()
	PlayerDataManager:Shutdown()
end)
