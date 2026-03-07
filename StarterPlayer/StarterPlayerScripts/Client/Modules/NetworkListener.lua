local NetworkListener = {}
NetworkListener.__index = NetworkListener

local SUFFIXES = {
	{ 1e12, "T" },
	{ 1e9, "B" },
	{ 1e6, "M" },
	{ 1e3, "K" },
}

local function formatNumber(value)
	local absValue = math.abs(value)

	for _, item in ipairs(SUFFIXES) do
		local threshold = item[1]
		local suffix = item[2]

		if absValue >= threshold then
			return string.format("%.1f%s", value / threshold, suffix)
		end
	end

	return tostring(math.floor(value))
end

function NetworkListener.new(remotes, ui)
	local self = setmetatable({}, NetworkListener)
	self.Remotes = remotes
	self.UI = ui
	self.State = nil
	self.LastSnapshotAt = 0
	self.Connections = {}
	self._toastToken = 0
	return self
end

function NetworkListener:GetSnapshotAge()
	if self.LastSnapshotAt <= 0 then
		return nil
	end
	return os.clock() - self.LastSnapshotAt
end

function NetworkListener:ShowToast(payload)
	local label = self.UI.ToastLabel
	if not label then
		return
	end

	local message = ""
	if typeof(payload) == "table" then
		message = tostring(payload.message or "")
	else
		message = tostring(payload)
	end

	if message == "" then
		return
	end

	self._toastToken += 1
	local currentToken = self._toastToken

	label.Visible = true
	label.Text = message

	task.delay(2.5, function()
		if self._toastToken == currentToken and label then
			label.Visible = false
		end
	end)
end

function NetworkListener:Render()
	local state = self.State
	if not state then
		return
	end

	self.UI.CurrencyLabel.Text = ("Shards: %s"):format(formatNumber(state.Shards))
	self.UI.LevelLabel.Text = ("Level: %d"):format(state.Level)
	self.UI.PrestigeLabel.Text = ("Ascensions: %d | x%.2f | A:%d U:%d"):format(
		state.Prestige,
		state.GainMultiplier,
		state.AchievementCount or 0,
		state.UnlockCount or 0
	)
	self.UI.PassiveLabel.Text = ("Passive: +%s / sec"):format(formatNumber(state.PassiveIncomePerSecond))

	local xpRatio = 0
	if state.XPNeeded > 0 then
		xpRatio = math.clamp(state.XP / state.XPNeeded, 0, 1)
	end

	self.UI.XPBarFill.Size = UDim2.fromScale(xpRatio, 1)
	self.UI.XPLabel.Text = ("XP: %d / %d"):format(state.XP, state.XPNeeded)

	self.UI.ToolButton.Text = ("Extractor\nLv.%d  |  Cost %s"):format(
		state.Upgrades.Tool,
		formatNumber(state.UpgradeCosts.Tool)
	)

	self.UI.DroneButton.Text = ("Drone Bay\nLv.%d  |  Cost %s"):format(
		state.Upgrades.Drone,
		formatNumber(state.UpgradeCosts.Drone)
	)

	self.UI.CritButton.Text = ("Overcharge\nLv.%d  |  Cost %s"):format(
		state.Upgrades.Crit,
		formatNumber(state.UpgradeCosts.Crit)
	)

	if state.CanPrestige then
		self.UI.PrestigeButton.Text = ("ASCEND NOW\nNext Multiplier x%.2f"):format(state.PrestigeRequirements.NextMultiplier)
	else
		self.UI.PrestigeButton.Text = ("Ascend at Lv.%d + %s Shards"):format(
			state.PrestigeRequirements.Level,
			formatNumber(state.PrestigeRequirements.Shards)
		)
	end
end

function NetworkListener:Init()
	table.insert(self.Connections, self.Remotes.DataSnapshot.OnClientEvent:Connect(function(snapshot)
		if typeof(snapshot) ~= "table" then
			return
		end

		self.LastSnapshotAt = os.clock()
		self.State = snapshot
		self:Render()
	end))

	table.insert(self.Connections, self.Remotes.Toast.OnClientEvent:Connect(function(payload)
		self:ShowToast(payload)
	end))

	if self.Remotes.RewardEvent then
		table.insert(self.Connections, self.Remotes.RewardEvent.OnClientEvent:Connect(function(payload)
			if typeof(payload) ~= "table" then
				return
			end
			local rewardCount = #((payload.rewards) or {})
			if rewardCount > 0 then
				self:ShowToast(("%d reward(s) unlocked!"):format(rewardCount))
			end
		end))
	end
end

function NetworkListener:Destroy()
	for _, connection in ipairs(self.Connections) do
		connection:Disconnect()
	end
	table.clear(self.Connections)
end

return NetworkListener
