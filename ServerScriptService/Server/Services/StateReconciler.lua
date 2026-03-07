local StateReconciler = {}
StateReconciler.__index = StateReconciler

function StateReconciler:ReconcilePlayerData(data, defaultData)
	if type(data) ~= "table" or type(defaultData) ~= "table" then
		return
	end

	for key, value in pairs(defaultData) do
		if data[key] == nil then
			if type(value) == "table" then
				data[key] = {}
				self:ReconcilePlayerData(data[key], value)
			else
				data[key] = value
			end
		elseif type(value) == "table" and type(data[key]) == "table" then
			self:ReconcilePlayerData(data[key], value)
		end
	end
end

function StateReconciler:ReconcileNodes(nodes, setNodeActive)
	for nodeId, node in pairs(nodes) do
		if node.Part and node.Part.Parent then
			local active = node.Part:GetAttribute("Active") ~= false
			if node.Busy and active then
				node.Busy = false
				setNodeActive(nodeId, true)
			end
		end
	end
end

return setmetatable({}, StateReconciler)
