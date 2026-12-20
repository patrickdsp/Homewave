-- Homewave: songs of sources other than Plex have an address of their own (homewave://source/group/item).
-- The real link is asked for when the song is opened, so it is always fresh and is never in a playlist.
-- A song that cannot be opened is skipped by the player, as a missing file is.
local utils = require 'mp.utils'
local app = debug.getinfo(1, 'S').source:match('^@(.*)/[^/]*$') or '/opt/homewave'

local tries, since, now = 0, 0, nil
local function live(path) return (path or ''):sub(1, 17) == 'homewave://radio/' end  -- internet radio: see below
mp.register_event('start-file', function() now = mp.get_property('path') end)

local function open(path)
    local r = mp.command_native({name = 'subprocess', playback_only = false, capture_stdout = true, capture_stderr = true,
                                 args = {'python3', app .. '/sources.py', 'open', path}})
    local d = r and r.status == 0 and utils.parse_json(r.stdout) or nil
    if not d then
        io.stderr:write(r and r.stderr or 'could not open a song of another source\n')  -- to Homewave's log
        return
    end
    mp.set_property_native('file-local-options/http-header-fields', d.headers)
    if d.start and d.start > 0 then mp.set_property('file-local-options/start', tostring(d.start)) end
    if live(path) then
        mp.set_property('file-local-options/network-timeout', '15')  -- a silent server counts as away after this
    end
    mp.set_property('stream-open-filename', d.link)
end

mp.add_hook('on_load', 5, function(hook)
    local path = mp.get_property('path', '')
    if path:sub(1, 11) ~= 'homewave://' then return end
    if tries == 0 then return open(path) end
    hook:defer()  -- a live stream that stopped: wait a little longer each time before asking again
    mp.add_timeout(math.min(2 ^ (tries - 1), 30), function()
        open(path)
        hook:cont()
    end)
end)

-- Internet radio has no end: when a stream stops, the player opens it again (--loop-playlist=force). The number of
-- tries is for the web page to tell: none once sound comes in. A stream that keeps dropping still waits longer.
local function tried(n)
    tries = n
    mp.set_property_native('user-data/homewave/tries', n)
end

mp.register_event('playback-restart', function()
    since = mp.get_time()
    mp.set_property_native('user-data/homewave/tries', 0)
end)
mp.register_event('end-file', function(e)
    if not live(now) then return end
    if mp.get_property_number('playlist-count', 1) > 1 then return tried(0) end  -- between songs: on to the next song
    if e.reason ~= 'eof' and e.reason ~= 'error' then return tried(0) end
    tried(since > 0 and mp.get_time() - since > 30 and 1 or tries + 1)
    since = 0
end)

-- What was kept while a live stream was stopped is old news: start again at what is on air now.
local stopped = nil
mp.observe_property('pause', 'bool', function(_, p)
    if p then
        stopped = stopped or mp.get_time()
    else
        if stopped and mp.get_time() - stopped > 1 and live(mp.get_property('path')) then
            mp.commandv('playlist-play-index', 'current')
        end
        stopped = nil
    end
end)

-- What could not be played is written down, one line each, for the web page to tell (skipped() in radio-gui).
local LIST = '/tmp/radio-skipped'

mp.register_event('end-file', function(e)
    if e.reason ~= 'error' or not now or live(now) and mp.get_property_number('playlist-count', 1) < 2 then return end
    local f = io.open(LIST, 'r')
    local big = f and f:seek('end') > 60000
    if f then f:close() end
    f = io.open(LIST, big and 'w' or 'a')  -- a music folder that is away fails song after song: start over
    if not f then return end
    f:write(utils.format_json({ts = os.time(), path = now}) .. '\n')
    f:close()
end)
