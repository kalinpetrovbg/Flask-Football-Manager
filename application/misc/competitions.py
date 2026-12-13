"""Private cross-league demo competitions. No external schedules required."""
from copy import deepcopy
import random

from application import db
from application.models import Teams, Players, CompetitionSeason
from application.misc.career import is_catalog
from application.misc.match_engine import Club, simulate
from application.misc.lineups import auto_selection, validate_selection
from application.misc.player_attributes import skills_for_players


def league_rounds(ids):
    rotation=list(ids)
    if len(rotation)<2 or len(rotation)%2:
        raise ValueError("An even number of clubs is required.")
    rounds=[]
    for _ in range(len(rotation)-1):
        rounds.append([[rotation[i],rotation[-1-i]] for i in range(len(rotation)//2)])
        rotation=[rotation[0],rotation[-1],*rotation[1:-1]]
    return rounds


CUP_KINDS = {"cup", "mini_cup"}


def new_season(user_id,team_id,kind):
    clubs=[t.id for t in Teams.query.order_by(Teams.name).all() if is_catalog(t)]
    if team_id not in clubs or len(clubs)<10:
        raise ValueError("A complete catalog club is required.")
    if kind in CUP_KINDS:
        size=4 if kind=="mini_cup" else 8
        rng=random.SystemRandom()
        ids=[team_id]+rng.sample([i for i in clubs if i!=team_id],size-1)
        rng.shuffle(ids)
        rounds=[[[ids[i],ids[i+1]] for i in range(0,len(ids),2)]]
    elif kind=="league":
        ids=clubs
        rounds=league_rounds(ids)
    else:
        raise ValueError("Unknown competition.")
    season=CompetitionSeason(user_id=user_id,team_id=team_id,kind=kind,
        data={"clubs":ids,"rounds":rounds,"results":[],"round":0},finished=False)
    db.session.add(season)
    return season


def current_pair(season):
    if season.finished:
        return None
    return next((pair for pair in season.data["rounds"][season.data["round"]] if season.team_id in pair),None)


def next_opponent(season):
    pair=current_pair(season)
    return next((i for i in pair if i!=season.team_id),None) if pair else None


def ai_score(first,second,seed,knockout=False):
    teams=[db.session.get(Teams,i) for i in (first,second)]
    rosters=[Players.query.filter_by(team_id=t.id).all() for t in teams]
    skills=skills_for_players(rosters[0]+rosters[1])
    clubs=[Club.from_team(t,p,skills) for t,p in zip(teams,rosters)]
    final=simulate(*clubs,rng=random.Random(seed),knockout=knockout)[-1]
    return {"score":final["score"],"penalties":final.get("penalties")}


def complete_round(season, score, score_fn=None, penalties=None):
    """Record the user's completed fixture and all other fixtures in its round."""
    data=deepcopy(season.data)
    if season.finished or not current_pair(season):
        raise ValueError("No current fixture.")
    while True:
        round_number=data["round"]
        pairs=data["rounds"][round_number]
        winners=[]
        for first,second in pairs:
            result_penalties=None
            if season.team_id in (first,second):
                result=list(score if first==season.team_id else reversed(score))
                if penalties:
                    result_penalties=list(penalties if first==season.team_id else reversed(penalties))
            else:
                seed=f"{season.id}:{round_number}:{first}:{second}"
                if score_fn is None:
                    outcome=ai_score(first,second,seed,knockout=season.kind in CUP_KINDS)
                    result=outcome["score"]
                    result_penalties=outcome["penalties"]
                else:
                    result=score_fn(first,second,seed)
            record={"round":round_number,"clubs":[first,second],"score":result}
            if season.kind in CUP_KINDS:
                if result[0]==result[1]:
                    # Existing pre-extra-time snapshots may not have a shootout score.
                    if result_penalties:
                        winner=first if result_penalties[0]>result_penalties[1] else second
                        record["penalty_score"]=result_penalties
                    else:
                        winner=random.Random(f"penalty:{season.id}:{round_number}:{first}:{second}").choice([first,second])
                    record["penalties"]=True
                else:
                    winner=first if result[0]>result[1] else second
                record["winner"]=winner
                winners.append(winner)
            data["results"].append(record)
        data["round"]+=1
        if season.kind=="league":
            season.finished=data["round"]>=len(data["rounds"])
            break
        if len(winners)==1:
            season.finished=True
            data["champion"]=winners[0]
            break
        data["rounds"].append([[winners[i],winners[i+1]] for i in range(0,len(winners),2)])
        if season.team_id in winners:
            break
        # After elimination, finish remaining AI-only cup rounds.
    season.data=data
    season.pending_match_id=None


def standings(data):
    table={i:{"id":i,"played":0,"won":0,"draw":0,"lost":0,"gf":0,"ga":0,"points":0} for i in data["clubs"]}
    for match in data["results"]:
        for side in range(2):
            row=table[match["clubs"][side]]
            gf,ga=match["score"][side],match["score"][1-side]
            row["played"]+=1
            row["gf"]+=gf
            row["ga"]+=ga
            row["won"]+=int(gf>ga)
            row["draw"]+=int(gf==ga)
            row["lost"]+=int(gf<ga)
            row["points"]+=3 if gf>ga else 1 if gf==ga else 0
    return sorted(table.values(),key=lambda x:(-x["points"],-(x["gf"]-x["ga"]),-x["gf"],x["id"]))
