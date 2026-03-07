local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local UserInputService = game:GetService("UserInputService")
local ContextActionService = game:GetService("ContextActionService")
local Workspace = game:GetService("Workspace")

local LocalPlayer = Players.LocalPlayer
local PlayerGui = LocalPlayer:WaitForChild("PlayerGui")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local GameConfig = require(Shared:WaitForChild("Config"):WaitForChild("GameConfig"))
local Remotes = Shared:WaitForChild("Remotes")

local NetworkListener = require(script.Parent:WaitForChild("Modules"):WaitForChild("NetworkListener"))
local RecoveryController = require(script.Parent:WaitForChild("Modules"):WaitForChild("RecoveryController"))

local ResourceNodesFolder = Workspace:WaitForChild("ResourceNodes")

local function createLabel(parent, name, size, position, text)
	local label = Instance.new("TextLabel")
	label.Name = name
	label.Size = size
	label.Position = position
	label.BackgroundTransparency = 0.2
	label.BackgroundColor3 = Color3.fromRGB(20, 20, 28)
	label.TextColor3 = Color3.fromRGB(255, 255, 255)
	label.Font = Enum.Font.GothamBold
	label.TextScaled = true
	label.Text = text
	label.Parent = parent
	return label
end

local function createButton(parent, name, size, position, text)
	local button = Instance.new("TextButton")
	button.Name = name
	button.Size = size
	button.Position = position
	button.BackgroundColor3 = Color3.fromRGB(45, 60, 90)
	button.TextColor3 = Color3.fromRGB(255, 255, 255)
	button.Font = Enum.Font.GothamBold
	button.TextScaled = true
	button.Text = text
	button.AutoButtonColor = true
	button.Parent = parent
	return button
end

local function getOrCreateUI()
	local screenGui = PlayerGui:FindFirstChild("MainHUD")

	if not screenGui then
		screenGui = Instance.new("ScreenGui")
		screenGui.Name = "MainHUD"
		screenGui.ResetOnSpawn = false
		screenGui.Parent = PlayerGui

		local hudFrame = Instance.new("Frame")
		hudFrame.Name = "HUDFrame"
		hudFrame.Size = UDim2.fromScale(0.32, 0.24)
		hudFrame.Position = UDim2.fromScale(0.02, 0.02)
		hudFrame.BackgroundColor3 = Color3.fromRGB(15, 15, 20)
		hudFrame.BackgroundTransparency = 0.15
		hudFrame.Parent = screenGui

		createLabel(hudFrame, "CurrencyLabel", UDim2.fromScale(0.95, 0.18), UDim2.fromScale(0.025, 0.04), "Shards: 0")
		createLabel(hudFrame, "LevelLabel", UDim2.fromScale(0.95, 0.14), UDim2.fromScale(0.025, 0.24), "Level: 1")
		createLabel(hudFrame, "PrestigeLabel", UDim2.fromScale(0.95, 0.14), UDim2.fromScale(0.025, 0.40), "Ascensions: 0 | x1.00")
		createLabel(hudFrame, "PassiveLabel", UDim2.fromScale(0.95, 0.14), UDim2.fromScale(0.025, 0.56), "Passive: +0 / sec")

		local xpBarBackground = Instance.new("Frame")
		xpBarBackground.Name = "XPBarBackground"
		xpBarBackground.Size = UDim2.fromScale(0.95, 0.12)
		xpBarBackground.Position = UDim2.fromScale(0.025, 0.73)
		xpBarBackground.BackgroundColor3 = Color3.fromRGB(35, 35, 50)
		xpBarBackground.Parent = hudFrame

		local xpBarFill = Instance.new("Frame")
		xpBarFill.Name = "XPBarFill"
		xpBarFill.Size = UDim2.fromScale(0, 1)
		xpBarFill.BackgroundColor3 = Color3.fromRGB(85, 170, 255)
		xpBarFill.BorderSizePixel = 0
		xpBarFill.Parent = xpBarBackground

		createLabel(xpBarBackground, "XPLabel", UDim2.fromScale(1, 1), UDim2.fromScale(0, 0), "XP: 0 / 50").BackgroundTransparency = 1

		local interactButton = createButton(hudFrame, "InteractButton", UDim2.fromScale(0.95, 0.12), UDim2.fromScale(0.025, 0.87), "Move to a crystal")
		interactButton.Visible = false
		interactButton.BackgroundColor3 = Color3.fromRGB(70, 95, 140)

		local upgradePanel = Instance.new("Frame")
		upgradePanel.Name = "UpgradePanel"
		upgradePanel.Size = UDim2.fromScale(0.26, 0.42)
		upgradePanel.Position = UDim2.fromScale(0.72, 0.52)
		upgradePanel.BackgroundColor3 = Color3.fromRGB(15, 15, 20)
		upgradePanel.BackgroundTransparency = 0.15
		upgradePanel.Parent = screenGui

		createButton(upgradePanel, "ToolButton", UDim2.fromScale(0.92, 0.20), UDim2.fromScale(0.04, 0.05), "Extractor")
		createButton(upgradePanel, "DroneButton", UDim2.fromScale(0.92, 0.20), UDim2.fromScale(0.04, 0.29), "Drone Bay")
		createButton(upgradePanel, "CritButton", UDim2.fromScale(0.92, 0.20), UDim2.fromScale(0.04, 0.53), "Overcharge")
		createButton(upgradePanel, "PrestigeButton", UDim2.fromScale(0.92, 0.17), UDim2.fromScale(0.04, 0.77), "Ascend")

		local toast = createLabel(screenGui, "ToastLabel", UDim2.fromScale(0.32, 0.07), UDim2.fromScale(0.34, 0.05), "")
		toast.Visible = false
		toast.BackgroundColor3 = Color3.fromRGB(35, 55, 85)
	end

	local hudFrame = screenGui:WaitForChild("HUDFrame")
	local upgradePanel = screenGui:WaitForChild("UpgradePanel")
	local xpBarBackground = hudFrame:WaitForChild("XPBarBackground")

	return {
		ScreenGui = screenGui,
		HUDFrame = hudFrame,
		UpgradePanel = upgradePanel,
		CurrencyLabel = hudFrame:WaitForChild("CurrencyLabel"),
		LevelLabel = hudFrame:WaitForChild("LevelLabel"),
		PrestigeLabel = hudFrame:WaitForChild("PrestigeLabel"),
		PassiveLabel = hudFrame:WaitForChild("PassiveLabel"),
		XPBarBackground = xpBarBackground,
		XPBarFill = xpBarBackground:WaitForChild("XPBarFill"),
		XPLabel = xpBarBackground:WaitForChild("XPLabel"),
		InteractButton = hudFrame:WaitForChild("InteractButton"),
		ToolButton = upgradePanel:WaitForChild("ToolButton"),
		DroneButton = upgradePanel:WaitForChild("DroneButton"),
		CritButton = upgradePanel:WaitForChild("CritButton"),
		PrestigeButton = upgradePanel:WaitForChild("PrestigeButton"),
		ToastLabel = screenGui:WaitForChild("ToastLabel"),
	}
end

local UI = getOrCreateUI()

local network = NetworkListener.new({
	DataSnapshot = Remotes:WaitForChild("DataSnapshot"),
	Toast = Remotes:WaitForChild("Toast"),
	RewardEvent = Remotes:WaitForChild("RewardEvent"),
}, UI)

network:Init()

local recovery = RecoveryController.new({
	SnapshotTimeout = GameConfig.ClientSnapshotTimeout,
	GetUI = function()
		return UI
	end,
	RebuildUI = function()
		UI = getOrCreateUI()
		network.UI = UI
		network:Render()
	end,
	ShowToast = function(message)
		network:ShowToast(message)
	end,
	GetSnapshotAge = function()
		return network:GetSnapshotAge()
	end,
	RequestResync = function()
		Remotes.RequestAction:FireServer("RequestResync", {})
	end,
})
recovery:Init()

local currentNodeId = nil
local currentNodePart = nil
local lastHarvestRequest = 0

local highlight = Instance.new("Highlight")
highlight.Name = "NearestNodeHighlight"
highlight.FillTransparency = 1
highlight.OutlineTransparency = 0
highlight.OutlineColor = Color3.fromRGB(90, 200, 255)
highlight.Enabled = false
highlight.Parent = Workspace

local function getRootPart()
	local character = LocalPlayer.Character or LocalPlayer.CharacterAdded:Wait()
	return character:FindFirstChild("HumanoidRootPart")
end

local function getNearestActiveNode()
	local root = getRootPart()
	if not root then
		return nil, nil, nil
	end

	local bestPart = nil
	local bestDistance = nil

	for _, child in ipairs(ResourceNodesFolder:GetChildren()) do
		if child:IsA("BasePart") and child:GetAttribute("Active") ~= false then
			local nodeId = child:GetAttribute("NodeId")
			if type(nodeId) == "string" then
				local distance = (child.Position - root.Position).Magnitude
				if distance <= GameConfig.HarvestRange and (not bestDistance or distance < bestDistance) then
					bestDistance = distance
					bestPart = child
				end
			end
		end
	end

	if bestPart then
		return bestPart:GetAttribute("NodeId"), bestPart, bestDistance
	end

	return nil, nil, nil
end

local function refreshInteractionTarget()
	local nodeId, part, distance = getNearestActiveNode()

	currentNodeId = nodeId
	currentNodePart = part

	if currentNodeId and currentNodePart then
		UI.InteractButton.Visible = true
		UI.InteractButton.Text = ("Extract Crystal\n[E] or Tap | %.1f studs"):format(distance)
		highlight.Enabled = true
		highlight.Adornee = currentNodePart
	else
		UI.InteractButton.Visible = false
		highlight.Enabled = false
		highlight.Adornee = nil
	end
end

local function requestHarvest()
	if not currentNodeId then
		return
	end

	local now = os.clock()
	if now - lastHarvestRequest < 0.1 then
		return
	end

	lastHarvestRequest = now
	Remotes.RequestAction:FireServer("HarvestNode", {
		nodeId = currentNodeId,
	})
end

UI.InteractButton.MouseButton1Click:Connect(requestHarvest)

UI.ToolButton.MouseButton1Click:Connect(function()
	Remotes.RequestAction:FireServer("BuyUpgrade", {
		upgradeId = "Tool",
	})
end)

UI.DroneButton.MouseButton1Click:Connect(function()
	Remotes.RequestAction:FireServer("BuyUpgrade", {
		upgradeId = "Drone",
	})
end)

UI.CritButton.MouseButton1Click:Connect(function()
	Remotes.RequestAction:FireServer("BuyUpgrade", {
		upgradeId = "Crit",
	})
end)

UI.PrestigeButton.MouseButton1Click:Connect(function()
	Remotes.RequestAction:FireServer("Prestige", {})
end)

ContextActionService:BindAction(
	"HarvestNearestNode",
	function(_actionName, inputState, _inputObject)
		if inputState == Enum.UserInputState.Begin then
			requestHarvest()
		end
	end,
	false,
	Enum.KeyCode.E,
	Enum.KeyCode.ButtonX
)

UserInputService.InputBegan:Connect(function(input, gameProcessedEvent)
	if gameProcessedEvent then
		return
	end

	if input.KeyCode == Enum.KeyCode.E then
		requestHarvest()
	end
end)

LocalPlayer.CharacterAdded:Connect(function()
	task.wait(0.5)
	refreshInteractionTarget()
end)

task.spawn(function()
	while true do
		refreshInteractionTarget()
		task.wait(0.1)
	end
end)
