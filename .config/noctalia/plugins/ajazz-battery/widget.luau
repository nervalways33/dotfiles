local lastText = "--"

local function refresh()
    noctalia.runAsync(
        { "sh", "-c", "exec python3 \"$HOME/.local/share/dotfiles-ajazz/ajazz_status.py\" --json" },
        function(result)
            if result.exitCode ~= 0 or not result.stdout then
                return
            end

            local out = result.stdout
            local bat = string.match(out, '"battery":%s*(%d+)')
            local dpi = string.match(out, '"dpi":%s*(%d+)')
            local mode = string.match(out, '"mode":%s*"([^"]+)"') or "unknown"
            local hz = string.match(out, '"polling_hz":%s*(%d+)')
            local charging = string.match(out, '"charging":%s*(%a+)') == "true"

            barWidget.setGlyph(charging and "battery-charging" or "mouse")
            if bat then
                lastText = dpi and (bat .. "% · " .. dpi) or (bat .. "%")
                barWidget.setText(lastText)
                local rows = {
                    { key = "Battery", value = bat .. "%" .. (charging and " (Charging)" or "") },
                    { key = "Mode", value = mode },
                }
                if dpi then
                    table.insert(rows, { key = "DPI", value = dpi })
                end
                if hz then
                    table.insert(rows, { key = "Polling", value = hz .. " Hz" })
                end
                barWidget.setTooltip(rows)
            else
                barWidget.setText("--")
                barWidget.setTooltip("AJAZZ AJ179 NL: disconnected")
            end
        end
    )
end

function update()
    noctalia.setUpdateInterval(2000)
    refresh()
end

function onClick()
    refresh()
end
