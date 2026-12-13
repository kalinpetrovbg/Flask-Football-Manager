"""Direct manager challenges, no public matchmaking or chat."""
import time
from flask import Blueprint, render_template, redirect, url_for, request, abort, flash
from flask_login import current_user, login_required
from sqlalchemy import or_
from application import db
from application.models import Users, MatchChallenge, QuickMatch
from application.misc.career import career_for
from application.misc.multiplayer import prepare_manager, has_live_match
from application.misc.match_engine import simulate

multiplayer=Blueprint("multiplayer",__name__)
INVITE_LIFETIME=86400


def lock_users(ids):
    users=db.session.execute(db.select(Users).where(Users.id.in_(ids)).order_by(Users.id).with_for_update()).scalars().all()
    return {u.id:u for u in users}


@multiplayer.get("/multiplayer.html")
@login_required
def multiplayers():
    rows=MatchChallenge.query.filter(or_(MatchChallenge.sender_id==current_user.id,
        MatchChallenge.recipient_id==current_user.id)).order_by(MatchChallenge.id.desc()).limit(50).all()
    ids={i for row in rows for i in (row.sender_id,row.recipient_id)}
    names={u.id:u.username for u in Users.query.filter(Users.id.in_(ids)).all()}
    return render_template("multiplayer.html",rows=rows,names=names,now=time.time(),lifetime=INVITE_LIFETIME,
                           active=bool(career_for(current_user.id,current_user.team_id)))


@multiplayer.post("/multiplayer/challenge")
@login_required
def challenge():
    username=request.form.get("username","").strip()[:64]
    recipient=Users.query.filter_by(username=username).first()
    if not recipient or recipient.id==current_user.id:
        flash("Choose another registered manager.","error")
        return redirect(url_for("multiplayer.multiplayers"))
    users=lock_users([current_user.id,recipient.id])
    sender=users[current_user.id]
    recipient=users[recipient.id]
    if not career_for(sender.id,sender.team_id) or not career_for(recipient.id,recipient.team_id):
        flash("Both managers need an active club career.","error")
        return redirect(url_for("multiplayer.multiplayers"))
    now=time.time()
    existing=MatchChallenge.query.filter(MatchChallenge.status=="pending",
        MatchChallenge.created_at>now-INVITE_LIFETIME,
        or_((MatchChallenge.sender_id==sender.id)&(MatchChallenge.recipient_id==recipient.id),
            (MatchChallenge.sender_id==recipient.id)&(MatchChallenge.recipient_id==sender.id))).first()
    if existing:
        flash("A challenge is already pending between you.","error")
    elif MatchChallenge.query.filter_by(sender_id=sender.id,status="pending").filter(
            MatchChallenge.created_at>now-INVITE_LIFETIME).count()>=10:
        flash("Too many pending challenges.","error")
    else:
        db.session.add(MatchChallenge(sender_id=sender.id,recipient_id=recipient.id,
            sender_team_id=sender.team_id,created_at=now,status="pending"))
        db.session.commit()
        flash("Challenge sent.","success")
    return redirect(url_for("multiplayer.multiplayers"))


@multiplayer.post("/multiplayer/challenge/<int:challenge_id>/<action>")
@login_required
def respond(challenge_id,action):
    row=db.get_or_404(MatchChallenge,challenge_id)
    if current_user.id not in (row.sender_id,row.recipient_id):
        abort(404)
    if action not in {"accept","decline","cancel"}:
        abort(404)
    if (action=="cancel" and current_user.id!=row.sender_id) or (action!="cancel" and current_user.id!=row.recipient_id):
        abort(403)
    users=lock_users([row.sender_id,row.recipient_id])
    db.session.refresh(row)
    if row.status!="pending":
        if row.match_id and action=="accept":
            return redirect(url_for("quick_game.match_page",match_id=row.match_id))
        return redirect(url_for("multiplayer.multiplayers"))
    if time.time()-row.created_at>=INVITE_LIFETIME:
        row.status="expired"
        db.session.commit()
        return redirect(url_for("multiplayer.multiplayers"))
    if action!="accept":
        row.status="cancelled" if action=="cancel" else "declined"
        db.session.commit()
        return redirect(url_for("multiplayer.multiplayers"))
    sender,recipient=users[row.sender_id],users[row.recipient_id]
    if sender.team_id!=row.sender_team_id:
        flash("The challenger changed clubs. Ask for a new challenge.","error")
        row.status="cancelled"
        db.session.commit()
        return redirect(url_for("multiplayer.multiplayers"))
    now=time.time()
    if any(has_live_match(i,now) for i in users):
        flash("One manager is already playing a match.","error")
        return redirect(url_for("multiplayer.multiplayers"))
    try:
        h,hxi,hbench,hshape,htactic,hs=prepare_manager(sender)
        a,axi,abench,ashape,atactic,as_=prepare_manager(recipient)
    except ValueError as exc:
        flash(str(exc),"error")
        return redirect(url_for("multiplayer.multiplayers"))
    frames=simulate(h,a,hshape,htactic,home_lineup=hxi,away_lineup=axi,away_formation=ashape,
        home_bench=hbench,away_bench=abench,away_tactic=atactic)
    match=QuickMatch(user_id=sender.id,started_at=time.time(),home=hs,away=as_,
                     formation=hshape,tactic=htactic,frames=frames)
    db.session.add(match)
    db.session.flush()
    row.status="accepted"
    row.match_id=match.id
    db.session.commit()
    return redirect(url_for("quick_game.match_page",match_id=match.id))
