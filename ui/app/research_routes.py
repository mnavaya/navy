"""Permission-gated Research & Innovation pages and CSRF-protected command forms."""
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse
import plotly.graph_objects as go
from modules import research as rs
from modules.permissions_ext import can
from .guard import guard
from .tzutil import to_chicago


def _chart(ideas):
    """Impact vs effort scatter of scored, still-open ideas (Plotly)."""
    pts = [i for i in ideas if i['priority'] is not None and i['status'] not in ('Adopted', 'Parked')]
    if not pts:
        return ''
    fig = go.Figure(go.Scatter(
        x=[i['effort'] for i in pts], y=[i['impact'] for i in pts], mode='markers+text',
        text=[i['id'] for i in pts], textposition='top center',
        hovertext=[f"{i['title']}<br>priority {i['priority']}" for i in pts], hoverinfo='text',
        marker=dict(size=[14 + 3 * i['votes'] for i in pts], color=[i['priority'] for i in pts], colorscale='Teal', showscale=True,
                    colorbar=dict(title='Priority'))))
    fig.update_layout(template='plotly_white', height=340, margin=dict(l=50, r=20, t=30, b=50),
                      xaxis=dict(title='Effort (1 low – 5 high)', range=[0.5, 5.5], dtick=1),
                      yaxis=dict(title='Impact (1 low – 5 high)', range=[0.5, 5.5], dtick=1))
    return fig.to_html(full_html=False, include_plotlyjs=False, config={'displayModeBar': False})


def register(app, templates, ctx, current_user):
    def render(request, user, template, error=None, status=200, **extra):
        return templates.TemplateResponse(request, template, ctx(
            request, user, page='research', error=error, to_chicago=to_chicago, rs=rs,
            can_manage=can(user, 'research.manage'), can_contribute=can(user, 'research.contribute'), **extra),
            status_code=status)

    def board(request, user, error=None, status=200):
        qp = request.query_params
        f = {k: qp.get(k, '') for k in ('status', 'division', 'category', 'q')}
        ideas = rs.list_ideas(user, **{k: v or None for k, v in f.items()})
        return render(request, user, 'research.html', error=error, status=status, section='board', f=f, ideas=ideas,
                      summary=rs.summary(user), chart=_chart(ideas),
                      journal=rs.verify_journal(user) if can(user, 'research.manage') else None)

    def watchlist(request, user, error=None, status=200):
        qp = request.query_params
        f = {k: qp.get(k, '') for k in ('q', 'evidence', 'tag')}
        items = rs.list_watch(user, **{k: v or None for k, v in f.items()})
        return render(request, user, 'research.html', error=error, status=status, section='watchlist', f=f, items=items,
                      tags=rs.all_tags(user), ideas=rs.list_ideas(user), summary=rs.summary(user), journal=None)

    def detail(request, user, idea_id, error=None, status=200):
        try:
            d = rs.get_idea(user, idea_id)
        except KeyError:
            raise HTTPException(404) from None
        return render(request, user, 'research_idea.html', error=error, status=status, section='board', **d)

    @app.get('/research', response_class=HTMLResponse)
    def research_board(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse('/login', status_code=303)
        guard(user, 'research.view', 'ui:research:board')
        return board(request, user)

    @app.get('/research/watchlist', response_class=HTMLResponse)
    def research_watchlist(request: Request):
        user = current_user(request)
        if not user:
            return RedirectResponse('/login', status_code=303)
        guard(user, 'research.view', 'ui:research:watchlist')
        return watchlist(request, user)

    @app.get('/research/ideas/{idea_id}', response_class=HTMLResponse)
    def research_idea(request: Request, idea_id: str):
        user = current_user(request)
        if not user:
            return RedirectResponse('/login', status_code=303)
        guard(user, 'research.view', 'ui:research:idea')
        return detail(request, user, idea_id)

    @app.get('/research/ideas/{idea_id}/brief', response_class=HTMLResponse)
    def research_brief(request: Request, idea_id: str, format: str = 'html'):
        user = current_user(request)
        if not user:
            return RedirectResponse('/login', status_code=303)
        guard(user, 'research.view', 'ui:research:brief')
        try:
            b = rs.brief(user, idea_id)
        except KeyError:
            raise HTTPException(404) from None
        if format == 'md':
            return PlainTextResponse(rs.brief_markdown(b), media_type='text/markdown; charset=utf-8',
                                     headers={'Content-Disposition': f'attachment; filename="morut-brief-{idea_id}.md"'})
        return render(request, user, 'research_brief.html', b=b, section='board')

    async def command(request, action, idea_id=None, back='/research'):
        user = current_user(request)
        if not user:
            return RedirectResponse('/login', status_code=303)
        guard(user, 'research.view', 'ui:research')
        guard(user, rs.ACTION_PERMS[action], 'ui:research:' + action)
        form = dict(await request.form())
        if idea_id:
            form['idea_id'] = idea_id
        try:
            rid = rs.mutate(user, action, form)
        except ValueError as e:
            if idea_id:
                return detail(request, user, idea_id, error=str(e), status=400)
            return (watchlist if action == 'watch' else board)(request, user, error=str(e), status=400)
        if action == 'idea':
            return RedirectResponse(f'/research/ideas/{rid}?saved=1', status_code=303)
        return RedirectResponse(back + '?saved=1', status_code=303)

    @app.post('/research/ideas')
    async def research_submit(request: Request):
        return await command(request, 'idea')

    @app.post('/research/watchlist')
    async def research_add_watch(request: Request):
        return await command(request, 'watch', back='/research/watchlist')

    @app.post('/research/ideas/{idea_id}/{action}')
    async def research_idea_action(request: Request, idea_id: str, action: str):
        if action not in ('vote', 'comment', 'status', 'score'):
            raise HTTPException(404)
        return await command(request, action, idea_id, back=f'/research/ideas/{idea_id}')
