"""Reproduce multiplayer replica/retry behavior with real Lua and a timed queue."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent
with TemporaryDirectory(prefix='fd-avatar-scope-') as folder:
    scripts = Path(folder) / 'Scripts'
    shutil.copytree(ROOT / 'fd_clothing_guard/Scripts', scripts,
                    ignore=shutil.ignore_patterns('*.dll'))
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().directory = str(scripts) + '/'
    lua.execute((ROOT / 'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua.execute('''
        timers={};timer_calls=0;role_reads=0
        local read_roles=proxy.GetAllRoles
        proxy.GetAllRoles=function(...) role_reads=role_reads+1;return read_roles(...) end
        function schedule(ms,callback) timers[#timers+1]={at=mock_time+ms/1000,callback=callback} end
        ExecuteWithDelay=schedule
        LoopAsync=function(ms,callback)
            local function run() if callback()~=true then schedule(ms,run) end end
            schedule(ms,run)
        end
        function advance(seconds)
            local target=mock_time+seconds;local safety=0
            while true do
                local index,at
                for i,item in ipairs(timers) do
                    if item.at<=target and (not at or item.at<at) then index=i;at=item.at end
                end
                if not index then break end
                safety=safety+1;assert(safety<200,'failure generated an unbounded callback chain')
                local item=table.remove(timers,index);mock_time=item.at
                timer_calls=timer_calls+1;item.callback()
            end
            mock_time=target
        end
        manager.IsActived=false;manager.CharacterUIIsOpened=false;room_active=false
        function new_replica(index)
            local actor=obj('AvatarPawn','/Game/Club.Room:PersistentLevel.Remote'..index,900+index)
            actor.bAvatarHasInitialized=true;actor.AvatarData={RoleId=1};actor.AC_Suit=room_com
            actor.OnSetAvatarDataFinished=delegate();actor.OnAvatarInitialized=delegate();actor.EventOnFemaleChanged=delegate()
            return actor
        end
    ''')
    lua.execute((scripts / 'main.lua').read_text(encoding='utf-8'),
                name='@' + str(scripts / 'main.lua'))
    lua.execute('''
        advance(3)
        local reads,bridges,scheduled=role_reads,bridge_serial,#timers
        for index=1,30 do
            local actor=new_replica(index)
            begin_post({get=function() return actor end})
            assert(#actor.OnAvatarInitialized:GetBindings()==0)
        end
        assert(role_reads==reads and bridge_serial==bridges and #timers==scheduled)
        -- The native local pawn exists, but Club has no corresponding custom
        -- manager yet. Its failure must not spawn another batch of wakes.
        local reads_before,callbacks_before=role_reads,timer_calls
        begin_post({get=function() return avatar end})
        advance(65)
        assert(role_reads-reads_before<=6,'repeated role catalogue refresh')
        assert(timer_calls-callbacks_before<30,'failure-driven timer growth')
        local waiting,paused=0,0
        for _,message in ipairs(logs) do
            if message:find('local avatar load waiting',1,true) then waiting=waiting+1 end
            if message:find('three attempts exhausted',1,true) then paused=paused+1 end
        end
        assert(waiting==1 and paused==1,'waiting log flood or retry budget missing')
        -- A real manager lifecycle permits recovery of the same parked pawn.
        room_active=true;advance(10)
        local after=role_reads
        avatar_initialized();advance(3)
        assert(role_reads-after<=1,'successful initialization restarted recovery work')
        -- A remote participant with the same role ID is still excluded once
        -- a local custom manager is present.
        local remote=new_replica(40);local reads,bridges=role_reads,bridge_serial
        begin_post({get=function() return remote end})
        assert(role_reads==reads and bridge_serial==bridges)
        -- TCode's local-action gate also suppresses completion events in idle.
        local performer=obj('A_HPerformer','/Game/Club.Room:PersistentLevel.OtherH',980)
        performer.IsMyHPerformer=true;performer.EventOnPlaying=delegate()
        begin_post({get=function() return performer end})
        local reads,scheduled=role_reads,#timers
        h_performer_playing(performer)
        assert(role_reads==reads and #timers==scheduled)
    ''')
print('Passed: 30 remote replicas cause no delegates/catalogue reads/wakes; local failures park after three spaced attempts; real manager resumes; idle experiment completion ignored.')
print('Lua/reflection simulation only; actual multiplayer frame time remains unverified.')
