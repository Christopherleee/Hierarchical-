local Players = game:GetService("Players")

local RuntimeWatchdogService = {}
RuntimeWatchdogService.__index = RuntimeWatchdogService

function RuntimeWatchdogService:Init(deps)
	if self._running then
		return
	end

	self._running = true
	self.Deps = deps

	task.spawn(function()
		while self._running do
			task.wait(deps.IntervalSeconds or 5)
			self:Tick()
		end
	end)
end

function RuntimeWatchdogService:Tick()
	local deps = self.Deps
	if not deps then
		return
	end

	if deps.EnsureDefaultNodes then
		deps.EnsureDefaultNodes()
	end

	if deps.StateReconciler then
		deps.StateReconciler:ReconcileNodes(deps.Nodes, deps.SetNodeActive)
	end

	local now = os.clock()
	for nodeId, node in pairs(deps.Nodes) do
		if node.Busy and node.RespawnTime and node.LastStateChange and now - node.LastStateChange > (node.RespawnTime + 6) then
			node.Busy = false
			node.LastStateChange = now
			deps.SetNodeActive(nodeId, true)
		end
	end

	if deps.PushSnapshot then
		for _, player in ipairs(Players:GetPlayers()) do
			if deps.IsPlayerLoaded(player) then
				deps.PushSnapshot(player)
			end
		end
	end
end

return setmetatable({}, RuntimeWatchdogService)
