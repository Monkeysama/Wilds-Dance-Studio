-- The only automatically executed MHWS VMD entry point.
-- Require now: callbacks do not retain autorun's temporary package.path.
local ok, player_or_error = pcall(require, 'MHWS_VMD_Player.implementer_player')
if not ok or player_or_error == nil then
    local reason = tostring(player_or_error)
    log.error('[MHWS VMD Player] failed to initialize: ' .. reason)
    re.on_draw_ui(function()
        if not imgui.tree_node('MHWS VMD Player') then return end
        imgui.text_colored('播放器加载失败 / Failed to load  ' .. reason, 0xFFFF6060)
        imgui.text('请检查日志并重载脚本 / Check the REFramework log and reset scripts.')
        imgui.tree_pop()
    end)
end
