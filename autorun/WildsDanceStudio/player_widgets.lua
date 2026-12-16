-- Song title and transport lead, filters follow, diagnostics stay behind Details.
-- Spacing 4/8/12/20, lettering 14/16/20/32 at REF's 16 px scale.
local L=require('WildsDanceStudio.player_text')
local M={}
local function color(rgb)
    return 0xff000000 | (rgb & 255)<<16 | (rgb & 0xff00) | rgb>>16
end
local ink,slate,field,line=color(0x131416),color(0x1d1e21),color(0x2d2e32),color(0x46474c)
local paper,muted=color(0xf5f3ef),color(0xb9babf)
local action,actionHover,actionDown=color(0xf1eadf),color(0xffffff),color(0xd6cbb9)
local accent,highlight,selection=color(0xd0b486),color(0xe8d0a6),color(0x39342f)
local empty,groove=color(0x191a1d),color(0xb89c72)
M.ink,M.slate,M.field,M.line=ink,slate,field,line
-- The library and Link panels read their emphasis color through M.peach.
M.paper,M.muted,M.peach=paper,muted,highlight
local origin,draw,scale
local bold=imgui.load_font('NotoSansSC-Bold.otf',16)
local function pos(x,y)
    return {origin.x+x*scale,origin.y+y*scale}
end
local function at(x,y) imgui.set_cursor_screen_pos(pos(x,y)) end
function M.box(x,y,w,h,c,round)
    draw:add_rect_filled(pos(x,y),pos(x+w,y+h),c,(round or 0)*scale,0)
end
function M.line_to(x,y,x2,y2,c,t)
    draw:add_line(pos(x,y),pos(x2,y2),c,(t or 1)*scale)
end
local function disc(x,y,r,c)
    draw:add_circle_filled(pos(x,y),r*scale,c,math.max(12,math.floor(r*1.4)))
end
local function ring(x,y,r,c,t)
    draw:add_circle(pos(x,y),r*scale,c,math.max(16,math.floor(r*1.3)),t*scale)
end
local function tri(x,y,x2,y2,x3,y3,c)
    draw:add_triangle_filled(pos(x,y),pos(x2,y2),pos(x3,y3),c)
end

-- Positions are in the host window's clip rectangle, including when it scrolls.
function M.begin()
    origin=imgui.get_cursor_screen_pos()
    draw=imgui.get_window_draw_list()
    imgui.push_item_width(-1)
    local width=imgui.calc_item_width()
    imgui.pop_item_width()
    scale=math.min(imgui.calc_text_size('M').y/16,math.max(.65,width/380))
    M.width=math.floor(width/scale)
    M.compact=M.width<640
    local v=imgui.ImGuiStyleVar
    imgui.push_style_var(v.FramePadding,Vector2f.new(10*scale,8*scale))
    imgui.push_style_var(v.FrameRounding,6*scale)
    imgui.push_style_var(v.GrabRounding,4*scale)
    imgui.push_font_size(16*scale)
    local function style(i,c) imgui.push_style_color(i,c-0x100000000) end
    style(0,paper)
    style(7,field);style(8,line);style(9,line)
    style(19,accent);style(20,highlight)
    style(21,field);style(22,line);style(23,selection)
    style(24,selection);style(25,line);style(26,selection)
end

function M.finish(height)
    imgui.pop_style_color(12)
    imgui.pop_font_size()
    imgui.pop_style_var(3)
    at(0,height)
    imgui.invisible_button('##panel-end',{1,1})
end

local function measure(s) return imgui.calc_text_size(s).x/scale end
local function fit_bytes(s,pixels,suffix)
    local lo,hi=0,utf8.len(s) or 0
    while lo<hi do
        local i=(lo+hi+1)//2
        local prefix=s:sub(1,utf8.offset(s,i+1)-1)
        if imgui.calc_text_size(prefix..suffix).x>pixels then hi=i-1 else lo=i end
    end
    return utf8.offset(s,lo+1)-1
end

function M.text(x,y,s,c,size,limit,align)
    if not s or s=='' then return end
    size=size or 16
    local strong=size>=19
    if strong then imgui.push_font(bold,size*scale) else imgui.push_font_size(size*scale) end
    if limit then
        local n=measure(s)
        if n>limit then
            local m=imgui.get_mouse()
            local p=pos(x,y)
            if m.x>=p[1] and m.x<p[1]+limit*scale and m.y>=p[2] and m.y<p[2]+size*scale then
                imgui.begin_tooltip()
                imgui.text(s)
                imgui.end_tooltip()
            end
            s=s:sub(1,fit_bytes(s,limit*scale,'…'))..'…'
            n=measure(s)
        end
        if align=='right' then x=x+limit-n elseif align=='center' then x=x+(limit-n)*.5 end
    end
    draw:add_text(pos(x,y),c or paper,s)
    if strong then imgui.pop_font() else imgui.pop_font_size() end
end

-- Both the details panel and the overlay need the entire attribution, even at narrow widths.
function M.credit_lines(credits,limit,z)
    z=z or scale
    imgui.push_font_size(14*z)
    local lines,width={},0
    local function add(label,value)
        while value and value~='' do
            local line=value
            if imgui.calc_text_size(value).x>limit*z then
                local n=fit_bytes(value,limit*z,'')
                line=value:sub(1,n):match('^(.*)%s+%S*$') or value:sub(1,n)
                if line=='' then line=value:sub(1,utf8.offset(value,2)-1) end
            end
            lines[#lines+1]={label=label,value=line}
            width=math.max(width,imgui.calc_text_size(line).x/z)
            label,value='',value:sub(#line+1):gsub('^%s+','')
        end
    end
    add('Motion author',credits.motion_author)
    add('Camera author',credits.camera_author)
    add('Original credit',credits.original_credit)
    imgui.pop_font_size()
    return lines,width
end

-- Four overlapping strokes in the 50 × 31 viewBox of StudioMark.vue.
local mark={
    {0,4, 8,4, 14.5,30, 7,30},
    {18,4, 25.4,4, 15,30, 8.25,30},
    {18,4, 26,4, 32.5,30, 25,30},
    {38,0, 47,0, 33,30, 26,30},
}
function M.logo(x,y)
    local z=.64
    y=y-15*z
    for _,p in ipairs(mark) do
        draw:add_quad_filled(pos(x+p[1]*z,y+p[2]*z),pos(x+p[3]*z,y+p[4]*z),
            pos(x+p[5]*z,y+p[6]*z),pos(x+p[7]*z,y+p[8]*z),accent)
    end
    disc(x+44.5*z,y+25.5*z,4.5*z,highlight)
end

-- A pair of soft reflections across the grooves, with the spindle kept fixed.
local function record(cx,cy,r,t)
    disc(cx+3,cy+5,r+2,0x65000000)
    disc(cx,cy,r,color(0x101012))
    ring(cx,cy,r-1,color(0x535154),1)
    local steps=r>60 and 17 or 7
    for i=1,steps do
        ring(cx,cy,r*(.34+.62*i/steps),i%5==0 and 0x37ffffff or 0x17ffffff,1)
    end
    for _,a in ipairs({-1.04,math.pi-1.04}) do
        for i=-8,8 do
            local v=a+i*.039
            local x,y=math.cos(v)*r,math.sin(v)*r
            local b,d=math.cos(v+.04)*r,math.sin(v+.04)*r
            local c=((9-math.abs(i))*3)<<24 | 0x00e1f1ff
            tri(cx,cy,cx+.98*x,cy+.98*y,cx+.98*b,cy+.98*d,c)
        end
    end
    disc(cx,cy,r*.32,ink)
    disc(cx,cy,r*.295,accent)
    ring(cx,cy,r*.255,highlight,1)
    disc(cx,cy,r*.076,ink)
    disc(cx,cy,r*.027,paper)
    disc(cx+math.cos(t)*r*.205,cy+math.sin(t)*r*.205,r*.026,ink)
end

function M.sleeve(top,h,t)
    local w=M.width
    M.box(0,top,w,h,slate)
    if w<560 then
        record(w-58,top+51,39,t)
        return
    end
    local band=math.min(w*.48,400)
    draw:push_clip_rect(pos(w-band,top),pos(w,top+h),true)
    draw:add_rect_filled_multi_color(pos(w-band,top),pos(w,top+h),slate,color(0x51443f),color(0x967e60),slate)
    local cx,cy=w-band*.315,top+h*.52
    local r=math.min(h*.65,band*.32)
    -- Fine curves echo the grooves without extending under the controls.
    for i=0,7 do
        local x,y=w-band,top+h*(.43+.045*i)
        for j=1,16 do
            local u=j/16
            local nx=w-band+u*band
            local ny=top+h*(.43+.045*i+(.24-.013*i)*math.sin(6.28*u)-.19*u)
            M.line_to(x,y,nx,ny,0x52aed7f5,1)
            x,y=nx,ny
        end
    end
    draw:add_rect_filled_multi_color(pos(w-band,top),pos(w-band*.54,top+h),slate,slate & 0xffffff,slate & 0xffffff,slate)
    ring(cx,cy,r+10,0x88bbdef4,1)
    record(cx,cy,r,t)
    draw:pop_clip_rect()
end

local function icon(id,x,y,c)
    local line=M.line_to
    if id=='Play' or id=='Resume' then tri(x-5,y-7,x-5,y+7,x+7,y,c)
    elseif id=='Pause' then
        M.box(x-6,y-7,4,14,c,1);M.box(x+2,y-7,4,14,c,1)
    elseif id=='Stop' then M.box(x-6,y-6,12,12,c,2)
    elseif id=='Next' or id=='Previous' then
        local d=id=='Next' and 1 or -1
        tri(x-6*d,y-7,x-6*d,y+7,x+4*d,y,c)
        line(x+6*d,y-7,x+6*d,y+7,c,2.2)
    elseif id=='Favorite' or id=='Unfavorite' then
        for i=0,9 do
            local a=i*math.pi*.2-math.pi*.5
            local b=a+math.pi*.2
            local r=i%2==0 and 10 or 4.8
            local t=i%2==0 and 4.8 or 10
            local ax,ay=x+math.cos(a)*r,y+math.sin(a)*r
            local bx,by=x+math.cos(b)*t,y+math.sin(b)*t
            line(ax,ay,bx,by,c,1.7)
            if id=='Unfavorite' then tri(x,y,ax,ay,bx,by,c) end
        end
    elseif id=='Add to playlist' or id=='Remove from playlist' then
        for i=0,2 do line(x-8,y-6+i*6,x+(i==0 and 7 or 0),y-6+i*6,c,1.7) end
        line(x+1,y+4,x+9,y+4,c,1.8)
        if id=='Add to playlist' then line(x+5,y,x+5,y+8,c,1.8) end
    end
end

local function hit(id,x,y,w,h)
    at(x,y)
    local pressed=imgui.button('##'..id,{w*scale,h*scale})
    return pressed,imgui.is_item_hovered(),imgui.is_item_active()
end

function M.button(id,x,y,w,h,kind,label)
    local pressed,hover,down=hit(id,x,y,w,h)
    local primary=kind=='primary'
    local selected=kind=='selected' or kind=='primaryLang'
    local bg=down and slate or hover and line or selected and selection or field
    if primary then bg=down and actionDown or hover and actionHover or action end
    local glyph=kind=='icon' or kind=='selected'
    local fg=primary and ink or selected and highlight or paper
    M.box(x,y,w,h,id=='Language' and ink or slate)
    if not glyph or hover or down then
        M.box(x,y,w,h,bg,(primary or glyph) and h/2 or 6)
    end
    if glyph then
        icon(id,x+w/2,y+h/2,fg)
        if hover then imgui.set_tooltip(L(id)) end
    else
        local mark=primary or id=='Stop'
        if mark then icon(id,x+(w-measure(L(id)))/2-5,y+h/2,fg) end
        M.text(x+(mark and 27 or 6),y+(h-16)/2,label or L(id),fg,16,w-(mark and 34 or 12),'center')
    end
    return pressed
end
function M.song_header(y,open)
    local w=M.width
    local pressed,hover=hit(open and 'Hide song settings' or 'Song settings',0,y,w,48)
    M.box(0,y,w,48,hover and field or slate)
    M.box(20,y,w-40,1,line)
    for i,x in ipairs({5,13,8}) do
        local row=y+12+i*6
        M.box(20,row,18,1.5,accent)
        disc(20+x,row+.75,2.5,highlight)
    end
    M.text(50,y+15,L('Song settings'),paper,17,w-258)
    M.text(w-200,y+17,L('Saved automatically'),muted,14,150,'right')
    local dy=open and -3 or 3
    M.line_to(w-34,y+24-dy,w-28,y+24+dy,highlight,2)
    M.line_to(w-28,y+24+dy,w-22,y+24-dy,highlight,2)
    return pressed
end
function M.tab(id,x,y,w,selected,label)
    local pressed,hover=hit(id,x,y,w,44)
    M.box(x,y,w,44,ink)
    M.text(x,y+13,label or L(id),selected and highlight or hover and paper or muted,16,w,'center')
    if selected then M.box(x+w*.31,y+39,w*.38,2,accent,1) end
    return pressed
end
function M.switch(id,x,y,w,on)
    local pressed,hover=hit(id,x,y,w,38)
    M.box(x,y,w,38,hover and field or slate)
    M.text(x+6,y+11,L(id),paper,16,w-66)
    M.box(x+w-48,y+9,40,20,on and color(0x847154) or line,10)
    disc(x+w-(on and 18 or 38),y+19,7,on and action or muted)
    return pressed
end
function M.combo(id,x,y,w,index,items)
    at(x,y)
    imgui.set_next_item_width(w*scale)
    local changed,next_index=imgui.combo('##'..id,index,items)
    return changed,next_index
end
function M.search(x,y,w,query,hint,id)
    at(x,y)
    imgui.set_next_item_width(w*scale)
    local edited,value=imgui.input_text('##'..(id or 'Search'),query)
    if value=='' and not imgui.is_item_active() then M.text(x+10,y+8,L(hint or 'Search songs'),muted,16,w-22) end
    return edited,value
end
function M.seat(i,x,y,w,name,selected)
    local pressed,hover,down=hit('Member '..i,x,y,w,40)
    M.box(x,y,w,40,slate)
    local bg=down and ink or hover and line or selected and selection or name and field or empty
    M.box(x,y,w,40,bg,6)
    if selected then M.box(x,y+7,3,26,accent,2) end
    if name or selected then disc(x+21,y+20,12,selected and highlight or slate) end
    M.text(x+8,y+12,tostring(i),selected and ink or muted,15,26,'center')
    M.text(x+42,y+12,name or '+  '..L('Choose next dancer'),(selected or name or hover) and paper or muted,16,w-50)
    return pressed
end
function M.slider(id,x,y,w,value,low,high,format)
    at(x,y)
    local transport=id=='Position (s)'
    local readout=transport and 0 or math.min(w*.38,72)
    imgui.set_next_item_width((w-readout)*scale)
    local changed,v=imgui.slider_float('##'..id,value,low,high,format)
    if changed then value=math.max(low,math.min(high,v)) end
    local active=imgui.is_item_active()
    if active then M.dragging=true end
    -- Keep native keyboard entry when Ctrl-clicking a value.
    if not active or (imgui.is_mouse_down(0) and not reframework:is_key_down(0x11)) then
        local n=math.max(0,math.min(1,(value-low)/(high-low)))
        local amount=string.format(format,value)
        local hover=imgui.is_item_hovered()
        local rail=w-readout-16
        local handle=x+8+n*rail
        M.box(x,y,w,32,transport and ink or slate)
        M.box(x+8,y+14,rail,5,line,3)
        if n>0 then M.box(x+8,y+14,n*rail,5,groove,3) end
        disc(handle,y+16,hover and 7 or 6,hover and paper or highlight)
        if not transport then
            M.text(x+w-readout,y+8,amount,paper,15,readout,'right')
        elseif hover or active then imgui.set_tooltip(amount..' s') end
    end
    return value,active
end

-- This uses the foreground layer, outside both the game GUI and REF's menu window.
function M.now_playing(entry,elapsed,count,studio,lang)
    local duration=entry.credits and 7 or 4.6
    if elapsed>=duration then return end
    local size=imgui.get_display_size()
    local z=math.max(.75,math.min(2,size.y/1080))
    local alpha=math.min(1,elapsed/.22,(duration-elapsed)/1.35)
    local x,y=size.x-32*z,(33-9*(1-alpha))*z
    local layer=imgui.get_foreground_draw_list()
    local function tint(rgb,a)
        return (rgb & 0xffffff) | math.floor((a or 255)*alpha)<<24
    end
    local title=entry.name:gsub('^%[VMD%] ','')
    local caption=L(entry.pose and 'Pose' or 'Now playing',lang)..'    /    '..L(studio or 'Current scene',lang)
    if count>1 then caption=caption..'    × '..count end
    local lines,credit_width={},0
    local column=L('Motion author',lang)=='Motion author' and 112 or 76
    if entry.credits then
        lines,credit_width=M.credit_lines(entry.credits,size.x*.36/z-column,z)
        credit_width=credit_width+column
    end
    local height=79+(#lines>0 and 12+22*#lines or 0)
    imgui.push_font(bold,23*z)
    local width=imgui.calc_text_size(title).x
    while width>size.x*.36 and utf8.len(title)>3 do
        title=title:sub(1,utf8.offset(title,-2)-1)..'…'
        width=imgui.calc_text_size(title).x
    end
    local left=x-math.max(width,238*z,credit_width*z)-44*z
    layer:add_rect_filled({left,y},{x,y+height*z},tint(ink,203),7*z,0)
    layer:add_rect_filled({x-4*z,y+12*z},{x,y+(height-12)*z},tint(accent),2*z,0)
    layer:add_text({x-width-21*z,y+36*z},tint(paper),title)
    imgui.pop_font()
    imgui.push_font_size(14*z)
    layer:add_text({x-imgui.calc_text_size(caption).x-21*z,y+13*z},tint(highlight),caption)
    if #lines>0 then
        layer:add_line({left+21*z,y+73*z},{x-21*z,y+73*z},tint(muted,65),z)
        for i,line in ipairs(lines) do
            local top=y+(85+(i-1)*22)*z
            layer:add_text({left+21*z,top},tint(highlight),L(line.label,lang))
            layer:add_text({left+(21+column)*z,top},tint(paper),line.value)
        end
    end
    imgui.pop_font_size()
end
return M
