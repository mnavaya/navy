"""Permission-gated Adult Care Center pages and CSRF-protected command forms."""
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from modules import adult_care as acc
from modules.permissions_ext import can
from .guard import guard
from .tzutil import to_chicago

# Field tuples: name, label, type, options. This fixed schema also drives accessible forms.
def F(name, label, kind='text', options=()):
    return {'name':name,'label':label,'type':kind,'options':options}

RES=F('resident_id','Resident ID (ACC-0001)')
DAY=F('day','Date (CST/CDT)','date')
TIME=F('time','Time (CST/CDT)','time')
NOTE=F('note','Staff-entered note — synthetic only','textarea')
PREF=('no preference','vegetarian','no pork','staff review flag')
FORMS={
 'residents':[
  ('resident','Add to waitlist',[RES,F('fee','Monthly fee (USD)','number'),F('dietary','Meal preference — not a clinical order','select',PREF)]),
  ('admit','Admit from waitlist',[RES,F('room_id','Room ID (HOME-07)'),DAY]),
  ('move','Move rooms',[RES,F('room_id','Destination room ID'),DAY]),
  ('moveout','Record move-out',[RES,DAY]),
  ('room','Add a room',[F('room_id','Room ID (HOME-09)'),F('beds','Beds (1–8)','number')])],
 'staffing':[
  ('caregiver','Add caregiver',[F('caregiver_id','De-identified caregiver ID (CG-006)'),F('role','Role','select',acc.ROLES)]),
  ('shift','Schedule a shift',[F('caregiver_id','Caregiver ID'),DAY,F('shift','Shift','select',acc.SHIFTS)]),
  ('cancel_shift','Cancel a shift',[F('shift_id','Shift ID')])],
 'daily':[
  ('activity','Plan activity',[DAY,TIME,F('title','Activity'),F('location','Location')]),
  ('meal','Plan meal',[DAY,F('slot','Meal','select',('breakfast','lunch','dinner','snack')),F('menu','Menu'),F('preference','Preference flag','select',PREF)]),
  ('task','Schedule personal-care task',[RES,DAY,TIME,F('task','Staff-defined operational task')]),
  ('complete_task','Complete task',[F('task_id','Task ID')])],
 'billing':[
  ('fee','Set monthly fee',[RES,F('fee','New monthly fee (USD)','number')]),
  ('invoice','Create monthly invoice',[RES,F('month','Fee month','month'),F('due','Due date','date')]),
  ('payment','Record payment received',[F('invoice_id','Invoice ID'),F('amount','Amount (USD)','number'),DAY,F('reference','De-identified receipt reference')])],
 'family':[
  ('visit','Book family visit',[RES,F('family_id','De-identified family ID (FAM-001)'),DAY,TIME]),
  ('visit_status','Log visit status',[F('visit_id','Visit ID'),F('status','Next status','select',('arrived','completed','cancelled'))]),
  ('update','Record family update',[RES,NOTE])],
 'incidents':[
  ('incident','Raise an incident / fall',[F('resident_id','Resident ID (optional)','optional'),F('kind','Incident type','select',('fall','near miss','environment','other')),F('location','Location'),NOTE]),
  ('incident_status','Progress incident',[F('incident_id','Incident ID'),F('status','Next status','select',acc.STATUSES[1:]),NOTE])]
}
TABLES={
 'residents':[('rooms','Rooms & beds'),('residents','Resident roster & waitlist')],
 'staffing':[('caregivers','Caregiver roster'),('shifts','Scheduled shifts')],
 'daily':[('activities','Daily activities'),('meals','Meal plans'),('tasks','Personal-care schedules')],
 'billing':[('invoices','Monthly invoices & arrears'),('payments','Payments received')],
 'family':[('visits','Family visit bookings & log'),('updates','Staff-written family updates')],
 'incidents':[('incidents','Incidents & falls'),('incident_events','Lifecycle history')]
}
# Rows are selected in the service by role, not merely hidden in the template.
HIDDEN=set()


def register(app, templates, ctx, current_user):
    def render(request,user,section,error=None,status=200):
        data=acc.snapshot(user,section,request.query_params.get('day'))
        forms=[(a,t,fields) for a,t,fields in FORMS.get(section,[]) if can(user,acc.ACTION_PERMS[a])]
        tables=[]
        for key,title in TABLES.get(section,[]):
            rows=data.get(key,[])
            cols=[k for k in rows[0] if k not in HIDDEN] if rows else []
            tables.append({'title':title,'rows':rows,'cols':cols})
        return templates.TemplateResponse(request,'adult_care.html',ctx(request,user,page='acc',acc=data,
            section=section,sections=[(s,s.title() if s!='daily' else 'Daily life') for s,p in acc.SECTIONS.items() if can(user,p)],
            tables=tables,forms=forms,error=error,to_chicago=to_chicago,
            journal=acc.verify_journal(user) if section=='incidents' and can(user,'acc.manage') else None),status_code=status)

    @app.get('/acc',response_class=HTMLResponse)
    def acc_overview(request:Request):
        user=current_user(request)
        if not user: return RedirectResponse('/login',status_code=303)
        guard(user,'acc.view','ui:acc:overview')
        try: return render(request,user,'overview')
        except ValueError as e: raise HTTPException(400,detail=str(e)) from e

    @app.get('/acc/{section}',response_class=HTMLResponse)
    def acc_page(request:Request,section:str):
        user=current_user(request)
        if not user: return RedirectResponse('/login',status_code=303)
        if section not in acc.SECTIONS: raise HTTPException(404)
        guard(user,acc.SECTIONS[section],'ui:acc:'+section)
        try: return render(request,user,section)
        except ValueError as e: raise HTTPException(400,detail=str(e)) from e

    @app.post('/acc/{section}/action/{action}')
    async def acc_action(request:Request,section:str,action:str):
        user=current_user(request)
        if not user: return RedirectResponse('/login',status_code=303)
        if action not in {a for a,_,_ in FORMS.get(section,[])}: raise HTTPException(404)
        guard(user,acc.SECTIONS[section],'ui:acc:'+section)
        guard(user,acc.ACTION_PERMS[action],'ui:acc:'+action)
        form=await request.form()
        try:
            acc.mutate(user,action,dict(form))
        except (ValueError,OverflowError) as e:
            return render(request,user,section,error=str(e),status=400)
        return RedirectResponse('/acc/'+section+'?saved=1',status_code=303)
