local Players = game:GetService("Players")
local DataStoreService = game:GetService("DataStoreService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local GameConfig = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("Config"):WaitForChild("GameConfig"))

local PlayerDataManager = {}
PlayerDataManager.__index = PlayerDataManager

local PlayerStore = DataStoreService:GetDataStore(GameConfig.DataStoreName)

local profiles = {}
local saveLocks = {}

local function deepCopy(value)
	if type(value) ~= "table" then
		return value
	end

	local newTable = {}
	for key, innerValue in pairs(value) do
		newTable[key] = deepCopy(innerValue)
	end

	return newTable
end

local function deepMerge(defaults, incoming)
	local result = deepCopy(defaults)

	if type(incoming) ~= "table" then
		return result
	end

	for key, value in pairs(incoming) do
		if type(value) == "table" and type(result[key]) == "table" then
			result[key] = deepMerge(result[key], value)
		else
			result[key] = deepCopy(value)
		end
	end

	return result
end

function PlayerDataManager:GetKey(player)
	return ("player_%d"):format(player.UserId)
end

function PlayerDataManager:Init()
	if self._initialized then
		return
	end

	self._initialized = true

	task.spawn(function()
		while true do
			task.wait(GameConfig.AutoSaveInterval)
			self:SaveAllDirty("Autosave")
		end
	end)
end

function PlayerDataManager:CreateLeaderstats(player)
	local leaderstats = player:FindFirstChild("leaderstats")
	if not leaderstats then
		leaderstats = Instance.new("Folder")
		leaderstats.Name = "leaderstats"
		leaderstats.Parent = player
	end

	local shards = leaderstats:FindFirstChild("Shards") or Instance.new("IntValue")
	shards.Name = "Shards"
	shards.Parent = leaderstats

	local level = leaderstats:FindFirstChild("Level") or Instance.new("IntValue")
	level.Name = "Level"
	level.Parent = leaderstats

	local prestige = leaderstats:FindFirstChild("Prestige") or Instance.new("IntValue")
	prestige.Name = "Prestige"
	prestige.Parent = leaderstats
end

function PlayerDataManager:RefreshLeaderstats(player)
	local profile = profiles[player]
	if not profile then
		return
	end

	local leaderstats = player:FindFirstChild("leaderstats")
	if not leaderstats then
		return
	end

	local data = profile.Data

	local shards = leaderstats:FindFirstChild("Shards")
	local level = leaderstats:FindFirstChild("Level")
	local prestige = leaderstats:FindFirstChild("Prestige")

	if shards then
		shards.Value = data.Shards
	end
	if level then
		level.Value = data.Level
	end
	if prestige then
		prestige.Value = data.Prestige
	end
end

function PlayerDataManager:LoadProfileAsync(player)
	if profiles[player] then
		return true
	end

	local key = self:GetKey(player)
	local success, result
	local loadedData = nil

	for attempt = 1, GameConfig.SaveRetryCount do
		success, result = pcall(function()
			return PlayerStore:GetAsync(key)
		end)

		if success then
			loadedData = result
			break
		end

		task.wait(GameConfig.SaveRetryDelay * attempt)
	end

	if not success then
		warn(("Failed to load data for %s: %s"):format(player.Name, tostring(result)))
		return false, result
	end

	local merged = deepMerge(GameConfig.DefaultData, loadedData)
	merged.SchemaVersion = GameConfig.SchemaVersion
	merged.LastSeen = os.time()

	profiles[player] = {
		Data = merged,
		Dirty = true,
		LastSave = 0,
		LoadedAt = os.time(),
	}

	self:CreateLeaderstats(player)
	self:RefreshLeaderstats(player)

	return true
end

function PlayerDataManager:GetData(player)
	local profile = profiles[player]
	return profile and profile.Data or nil
end

function PlayerDataManager:GetDataCopy(player)
	local data = self:GetData(player)
	if not data then
		return nil
	end

	return deepCopy(data)
end

function PlayerDataManager:IsLoaded(player)
	return profiles[player] ~= nil
end

function PlayerDataManager:Mutate(player, mutator)
	local profile = profiles[player]
	if not profile then
		return false, "ProfileNotLoaded"
	end

	local ok, err = pcall(mutator, profile.Data)
	if not ok then
		warn(("Mutation failed for %s: %s"):format(player.Name, tostring(err)))
		return false, err
	end

	profile.Data.LastSeen = os.time()
	profile.Dirty = true
	self:RefreshLeaderstats(player)

	return true, profile.Data
end

function PlayerDataManager:SaveProfileAsync(player, reason)
	local profile = profiles[player]
	if not profile then
		return true
	end

	if saveLocks[player.UserId] then
		return false, "AlreadySaving"
	end

	saveLocks[player.UserId] = true

	local payload = deepCopy(profile.Data)
	payload._Meta = {
		SavedAt = os.time(),
		Reason = reason or "Unknown",
	}

	local key = self:GetKey(player)
	local success = false
	local err = nil

	for attempt = 1, GameConfig.SaveRetryCount do
		local ok, result = pcall(function()
			PlayerStore:UpdateAsync(key, function(_oldValue)
				return payload
			end)
		end)

		if ok then
			success = true
			break
		else
			err = result
			task.wait(GameConfig.SaveRetryDelay * attempt)
		end
	end

	saveLocks[player.UserId] = nil

	if success then
		profile.Dirty = false
		profile.LastSave = os.time()
		return true
	end

	warn(("Failed to save data for %s: %s"):format(player.Name, tostring(err)))
	return false, err
end

function PlayerDataManager:SaveAllDirty(reason)
	for player, profile in pairs(profiles) do
		if player.Parent == Players and profile.Dirty then
			self:SaveProfileAsync(player, reason)
		end
	end
end

function PlayerDataManager:ReleaseProfile(player, reason)
	if not profiles[player] then
		return
	end

	local timeoutAt = os.clock() + 8
	while saveLocks[player.UserId] and os.clock() < timeoutAt do
		task.wait(0.1)
	end

	self:SaveProfileAsync(player, reason or "Release")
	profiles[player] = nil
end

function PlayerDataManager:Shutdown()
	for player in pairs(profiles) do
		self:SaveProfileAsync(player, "Shutdown")
	end
end

return setmetatable({}, PlayerDataManager)
