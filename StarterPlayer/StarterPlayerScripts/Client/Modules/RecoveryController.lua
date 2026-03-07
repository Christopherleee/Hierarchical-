local RecoveryController = {}
RecoveryController.__index = RecoveryController

function RecoveryController.new(deps)
	local self = setmetatable({}, RecoveryController)
	self.Deps = deps
	self._running = false
	self._uiFaults = 0
	return self
end

local function hasCriticalUI(ui)
	return ui
		and ui.CurrencyLabel
		and ui.LevelLabel
		and ui.PrestigeButton
		and ui.InteractButton
		and ui.ToastLabel
end

function RecoveryController:Init()
	if self._running then
		return
	end
	self._running = true

	task.spawn(function()
		while self._running do
			task.wait(2)
			self:Tick()
		end
	end)
end

function RecoveryController:Tick()
	local ui = self.Deps.GetUI()
	if not hasCriticalUI(ui) then
		self._uiFaults += 1
		self.Deps.RebuildUI()
		self.Deps.ShowToast("UI recovered.")
	end

	local age = self.Deps.GetSnapshotAge()
	if age and age > (self.Deps.SnapshotTimeout or 8) then
		self.Deps.RequestResync()
		self.Deps.ShowToast("Resync requested.")
	end
end

function RecoveryController:Destroy()
	self._running = false
end

return RecoveryController
