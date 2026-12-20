-- Homewave: songs of sources other than Plex have an address of their own (homewave://source/group/item).
-- The real link is asked for when the song is opened, so it is always fresh and is never in a playlist.
-- A song that cannot be opened is skipped by the player, as a missing file is.
local utils = require 'mp.utils'
local app = debug.getinfo(1, 'S').source:match('^@(.*)/[^/]*$') or '/opt/homewave'

mp.add_hook('on_load', 5, function()
    local path = mp.get_property('path', '')
    if path:sub(1, 11) ~= 'homewave://' then return end
    local r = mp.command_native({name = 'subprocess', playback_only = false, capture_stdout = true, capture_stderr = true,
                                 args = {'python3', app .. '/sources.py', 'open', path}})
    local d = r and r.status == 0 and utils.parse_json(r.stdout) or nil
    if not d then
        io.stderr:write(r and r.stderr or 'could not open a song of another source\n')  -- to Homewave's log
        return
    end
    mp.set_property_native('file-local-options/http-header-fields', d.headers)
    if d.start and d.start > 0 then mp.set_property('file-local-options/start', tostring(d.start)) end
    mp.set_property('stream-open-filename', d.link)
end)
