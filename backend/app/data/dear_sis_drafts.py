"""Editorial drafts for the "Dear Sis," series (see docs/DEAR_SIS_EDITORIAL_SERIES.md).

Data only: `flask dear-sis-drafts` (app/services/dear_sis.py) turns this into
CMS records, always as drafts. Nothing here is published automatically. The
article text was drafted from the series brief and must be reviewed, edited
and approved by a human editor before publication: each draft is marked
"AI-generated, human review required", which the publish check enforces.

Each original poster is an image block with `posterPlaceholder` and no media
until an editor uploads the poster into the media library and picks it in
the block (the publish check refuses a placeholder without its image).
Internal links point only at routes that exist today or at the series and
its sibling drafts, which go live together.
"""

SERIES = {
    "slug": "dear-sis",
    "name": "Dear Sis,",
    "subtitle": "Words for the woman becoming, rebuilding, healing and finding her way.",
    "description": (
        "Dear Sis, turns the original Women Shaping Futures posters into honest, practical articles about "
        "rebuilding, healing, self-belief and the parts of life that happen outside work."
    ),
    "seo": {
        "title": "Dear Sis, | Women Shaping Futures",
        "description": (
            "Dear Sis, is a Women Shaping Futures series for the woman becoming, rebuilding, healing and finding "
            "her way: honest, practical articles built on our original posters."
        ),
    },
}

# Proposed topics. `aliases` are slugs an existing topic may already use for
# the same subject; any existing match (by slug or by name) is reused and
# never renamed, so no topic is duplicated. New topics are created as drafts.
TOPICS = [
    {
        "slug": "personal-growth-wellbeing",
        "name": "Personal Growth & Wellbeing",
        "description": "Self-worth, confidence, growth and looking after yourself as a whole person, not only as a professional.",
        "aliases": ["personal-growth", "wellbeing", "personal-development", "self-development", "wellness", "self-growth"],
    },
    {
        "slug": "relationships-sisterhood",
        "name": "Relationships & Sisterhood",
        "description": "Friendship, family, partners, boundaries and the women who hold us up.",
        "aliases": ["relationships", "sisterhood", "friendship", "friendships"],
    },
    {
        "slug": "money-financial-independence",
        "name": "Money & Financial Independence",
        "description": "Everyday money decisions, financial confidence and building independence on your own terms.",
        "aliases": ["money", "personal-finance", "finance", "financial-independence", "financial-wellbeing", "money-matters"],
    },
    {
        "slug": "emotional-wellbeing-resilience",
        "name": "Emotional Wellbeing & Resilience",
        "description": "Stress, recovery, hard seasons and finding steadier ground.",
        "aliases": ["emotional-wellbeing", "mental-health", "resilience", "emotional-health", "mental-wellbeing"],
    },
    {
        "slug": "motherhood-life-transitions",
        "name": "Motherhood & Life Transitions",
        "description": "Motherhood, family change, starting over and the big turns a life can take.",
        "aliases": ["motherhood", "parenting", "life-transitions", "family", "mothers"],
    },
    {
        "slug": "womens-health-life-stages",
        "name": "Women's Health & Life Stages",
        "description": (
            "Medically reviewed coverage of women's health across life stages. General information only, "
            "never a substitute for advice from a qualified health professional."
        ),
        "aliases": ["womens-health", "women-health", "health", "health-and-wellness"],
        # Health coverage needs credible sources and review before anything
        # is published under it (see the content briefs).
        "disclaimer": (
            "This article is general information, not medical advice. Speak to a qualified health professional "
            "about your own situation."
        ),
    },
]

CREDIT = "Women Shaping Futures (@womenshapingfutures)"


def p(text):
    return {"type": "paragraph", "text": text}


def h2(text):
    return {"type": "heading", "level": 2, "text": text}


def h3(text):
    return {"type": "heading", "level": 3, "text": text}


def bullets(*items):
    return {"type": "list", "listStyle": "bullet", "items": list(items)}


def numbered(*items):
    return {"type": "list", "listStyle": "number", "items": list(items)}


def reflect(title, text, *items):
    block = {"type": "highlight", "title": title, "text": text}
    if items:
        block.update({"listStyle": "bullet", "items": list(items)})
    return block


def poster(key, alt, caption):
    return {
        "type": "image",
        "media": None,
        "posterPlaceholder": key,
        "alt": alt,
        "caption": caption,
        "credit": CREDIT,
    }


def quote(text):
    return {"type": "pullquote", "text": text, "attribution": "Dear Sis,"}


SERIES_LINK = '<a href="/series/dear-sis">Dear Sis,</a>'

ARTICLES = [
    # ------------------------------------------------------------------
    {
        "slug": "rebuild-your-life-after-a-difficult-year",
        "title": "How to Rebuild Your Life After a Difficult Year",
        "subtitle": "For every woman who fought hard to get her life back: what recovery really looks like, and how to take the next step.",
        "excerpt": (
            "A hard year does not end neatly on a date. Here is how to recover your footing, rebuild confidence "
            "and independence, and start a new chapter at a pace you can keep."
        ),
        "seo": {
            "title": "How to Rebuild Your Life After a Difficult Year | Dear Sis,",
            "description": (
                "Recovering from a hard year takes more than a fresh start. Practical, gentle steps to rebuild "
                "confidence, independence and routine, and to begin a new chapter at your own pace."
            ),
        },
        "topics": ["personal-growth-wellbeing", "emotional-wellbeing-resilience", "motherhood-life-transitions"],
        "poster_key": "dear-sis-rebuild",
        "content": [
            p(
                "Some years are not lived so much as survived. A relationship ends, a job disappears, someone you "
                "love becomes ill, money runs out before the month does, or several of these arrive at once. You "
                "keep going because there is no other option, and one day you notice that the worst of it has "
                "passed. What nobody tells you is that this moment can feel strange. Relief arrives, but so does "
                "exhaustion, and a quiet question: <em>now what?</em>"
            ),
            p(
                "If that is where you are, this piece is for you. It will not ask you to become a brand-new person "
                "by January. It is about the slower, more honest work of getting your life back, one decision at "
                "a time."
            ),
            poster(
                "dear-sis-rebuild",
                "A soft blush Women Shaping Futures poster with the words: To every woman who fought hard to get "
                "her life back this year, I hope next year gives you plenty of reasons to be glad you kept going.",
                "From the Women Shaping Futures poster collection.",
            ),
            h2("Recovery is not the same as starting over"),
            p(
                "After a hard season it is tempting to want a clean slate: a new city, a new routine, a new you. "
                "Sometimes a big change is right. More often, rebuilding starts with what is still standing. You "
                "still have your skills, the people who stayed, the habits that carried you through, and the "
                "knowledge you gained the hard way. Starting from those is not settling. It is building on solid "
                "ground."
            ),
            p(
                "It also helps to accept that recovery is rarely a straight line. You may have a good week and then "
                "a day that knocks you flat. That does not mean you are going backwards. Emotional recovery tends "
                "to move in waves, and a hard day after a run of better ones is usually part of the process rather "
                "than a sign that it has failed."
            ),
            h2("Take stock before you make plans"),
            p(
                "Before deciding what comes next, it is worth looking honestly at where you are now. Not where you "
                "think you should be, and not where you were before everything changed. A simple, judgement-free "
                "inventory can make a fog of worry more manageable."
            ),
            reflect(
                "Reflection: a gentle inventory",
                "Set aside twenty quiet minutes and write short answers. No one else needs to read them.",
                "What did this year take from me, and what did it leave me with?",
                "What is genuinely urgent right now, and what only feels urgent?",
                "Who showed up for me, and who do I want to spend more time with?",
                "What is one thing that helped, even a little, that I want to keep?",
            ),
            h2("Rebuild your foundations first"),
            p(
                "When life has been chaotic, the basics are usually the first thing to slip: sleep, meals, money, "
                "rest and a little routine. They are not glamorous, but they are the floor everything else stands "
                "on. Before you set ambitious goals, try to make the floor steady."
            ),
            bullets(
                "<strong>Routine:</strong> choose one or two anchors for your day, such as a regular time to wake "
                "up or a short walk, and keep them even when other things wobble.",
                "<strong>Money:</strong> write down what comes in, what must go out and what is owed. Seeing the "
                "real numbers, even uncomfortable ones, is often less frightening than guessing.",
                "<strong>Paperwork:</strong> deal with one postponed task a week, whether that is a bill, a form or "
                "an email you have been avoiding.",
                "<strong>Rest:</strong> treat recovery time as part of the plan, not a reward you have to earn.",
            ),
            h2("Regaining your independence, step by step"),
            p(
                "For many women, a difficult year also means a loss of independence. You may have relied on others "
                "for money, a place to stay or practical help, or simply had to let other people make decisions "
                "while you got through. Taking that independence back does not have to happen all at once. Small, "
                "deliberate choices rebuild it: opening an account in your own name, learning to manage a task "
                "someone else always handled, or saying no to something you would once have accepted out of "
                "obligation."
            ),
            p(
                "If your circumstances included a relationship that was controlling or unsafe, independence may "
                "also mean planning carefully and getting specialist support. You do not have to work that out "
                "alone. Local domestic abuse services, trusted friends and, where it applies, legal advice can help "
                "you plan safely."
            ),
            h2("Rebuilding confidence without forcing it"),
            p(
                "Confidence often takes a hit when life goes wrong, even when none of it was your fault. You may "
                "find yourself second-guessing decisions you used to make easily. Confidence rarely returns through "
                "positive thinking alone. It comes back through evidence: doing something, seeing that you managed "
                "it, and doing a slightly bigger thing next time."
            ),
            numbered(
                "Pick one small task you have been avoiding and finish it this week.",
                "Write down that you did it. Keep a running list of what you have handled.",
                "Choose the next step to be a little harder, not dramatically harder.",
                "When you doubt yourself, reread the list. It is your own record of keeping going.",
            ),
            quote("You do not need to feel ready to take the next small step. You only need to take it."),
            h2("Planning a new chapter at a pace you can keep"),
            p(
                "Once the ground feels steadier, you can start to look ahead. It is fine if your hopes for next "
                "year are modest. \"Feel rested more often\" or \"pay off one debt\" are as worthwhile as "
                "\"change careers\". If work is part of what you are rebuilding, the "
                '<a href="/career-hub">WSF Career Hub</a> gathers practical career guidance in one place, and our '
                '<a href="/resources">resources</a> include tools you can use at your own pace.'
            ),
            reflect(
                "Reflection: three reasons to be glad",
                "The poster wishes you plenty of reasons to be glad you kept going. Try naming them in advance.",
                "One thing I want to feel more of next year.",
                "One thing I want to have taken care of.",
                "One thing I want to try simply because I want to.",
            ),
            h2("A note for the hardest days"),
            p(
                "If a difficult year has left you feeling hopeless, or you are struggling to cope day to day, please "
                "reach out to someone you trust, your doctor or a local support line. If you are in immediate "
                "danger, or thinking about harming yourself, contact your local emergency number or a crisis line "
                "in your country straight away. Asking for help is not a step backwards. It is part of rebuilding."
            ),
            h2("Dear Sis,"),
            p(
                "You kept going when it would have been understandable to stop. That counts for more than you may "
                "realise right now. You do not have to have the next chapter figured out. You only need to begin "
                "it, gently, with the strength you already proved you have."
            ),
            p(
                f"Read more from {SERIES_LINK}, including "
                '<a href="/fighting-battles-no-one-sees">To the Woman Fighting Battles No One Sees</a> and '
                '<a href="/believe-in-your-potential">How to Believe in Your Potential When Life Makes You Doubt '
                "Yourself</a>."
            ),
        ],
    },
    # ------------------------------------------------------------------
    {
        "slug": "fighting-battles-no-one-sees",
        "title": "To the Woman Fighting Battles No One Sees",
        "subtitle": "On the struggles women keep private, the friendships that help, and how to find support when you need it.",
        "excerpt": (
            "Many women carry struggles they never mention. Why we keep them private, how good friendships help, "
            "and practical ways to talk, listen and find the right support."
        ),
        "seo": {
            "title": "To the Woman Fighting Battles No One Sees | Dear Sis,",
            "description": (
                "Many women carry private struggles. Why we stay silent, how to support a friend, how to start a "
                "hard conversation and where to turn for the right kind of help."
            ),
        },
        "topics": ["emotional-wellbeing-resilience", "relationships-sisterhood", "personal-growth-wellbeing"],
        "poster_key": "dear-sis-battles",
        "content": [
            p(
                "You can be the friend who always remembers birthdays, the colleague who holds the team together, "
                "the daughter who handles every family crisis, and still be fighting something no one knows about. "
                "From the outside your life may look fine. On the inside you might be dealing with grief, anxiety, "
                "money worries, a strained relationship, a health concern or a deep tiredness you cannot explain."
            ),
            p(
                "Plenty of women live like this for months or years: functioning well, answering \"I'm fine\", and "
                "quietly carrying more than anyone realises. This article is about those private battles, why they "
                "stay private, and how to make them a little less lonely."
            ),
            poster(
                "dear-sis-battles",
                "A soft blush Women Shaping Futures poster with the words: Girl to girl, I don't have many wishes "
                "this Christmas, but I wish you win those battles you don't tell anyone about. Love you, queen.",
                "We first shared this poster at Christmas. Its wish holds true in every season.",
            ),
            p(
                "We first shared this message at Christmas, a time when many people feel pressure to look happy "
                "and when private struggles can feel heavier. But the wish behind it is not seasonal. The battles "
                "you do not talk about do not stop in January, and neither should the support."
            ),
            h2("Why we keep our struggles to ourselves"),
            p(
                "There are many understandable reasons for staying quiet. Some women grew up being the reliable one "
                "and feel uncomfortable being on the receiving end of care. Some worry about being judged, or about "
                "news travelling further than they want. Some have spoken up before and were brushed off. Others "
                "simply do not have words yet for what they are going through."
            ),
            bullets(
                "Not wanting to be a burden to people who already have a lot on their plate.",
                "Fear that admitting a struggle will change how others see you, at home or at work.",
                "A belief that other people have it worse, so your problems do not count.",
                "Not knowing who would understand, or where to start.",
            ),
            p(
                "None of these reasons are a personal failing. But keeping everything inside for a long time can "
                "make a problem feel bigger and more permanent than it is, and it can cut you off from the people "
                "who would gladly help."
            ),
            h2("The quiet power of a good friend"),
            p(
                "Support does not always need to be professional or dramatic. Often it starts with one person who "
                "notices, asks, and listens without rushing to fix anything. That is the heart of sisterhood: not "
                "agreeing on everything, but being someone another woman can be honest with."
            ),
            h3("If you want to support a friend"),
            bullets(
                "Ask in a way that gives her room to answer honestly, such as \"How are you really doing?\", and be "
                "ready to hear more than \"fine\".",
                "Listen more than you talk. You do not need to have the answer.",
                "Offer something specific rather than \"let me know if you need anything\": a meal, a lift, an "
                "hour of company.",
                "Keep what she tells you private unless her safety is at risk.",
                "Keep checking in. One conversation rarely solves a long battle.",
            ),
            h2("How to start a hard conversation"),
            p(
                "If you are the one carrying something, opening up can feel like the hardest part. It may help to "
                "remember that you do not have to share everything at once, and you do not have to choose the "
                "perfect person. Choose someone who has been kind and trustworthy before."
            ),
            numbered(
                "Pick a calm moment and, if you can, a private place.",
                "Start small: \"I've been finding things hard lately and I wanted to tell someone.\"",
                "Say what would help: listening, advice, practical help, or simply not being alone.",
                "If the first conversation goes badly, it says more about that moment than about you. Try someone "
                "else.",
            ),
            reflect(
                "Reflection: who is on your team?",
                "Write down the names that come to mind for each question. Even one name is a start.",
                "Who could I call if I needed to talk tonight?",
                "Who would help with something practical?",
                "Who makes me feel like myself again?",
            ),
            h2("Knowing when to look for more support"),
            p(
                "Friends matter, but they are not a substitute for the right kind of help. If a struggle is "
                "affecting your sleep, appetite, work or relationships for weeks at a time, or you feel unable to "
                "cope, it is worth speaking to your doctor or a qualified counsellor or therapist. Depending on "
                "the battle, the right support might also be a debt adviser, a legal adviser, a support group or a "
                "specialist service."
            ),
            p(
                "If you ever feel that you might harm yourself, or you are in danger, please contact your local "
                "emergency number or a crisis line in your country immediately. You deserve help straight away."
            ),
            quote("Strength is not carrying everything alone. Sometimes it is letting someone carry it with you."),
            h2("Dear Sis,"),
            p(
                "Whatever you are fighting quietly, we hope you win it. And we hope you do not have to fight it "
                "alone. Tell one person. Accept one offer of help. Be, for someone else, the friend who asks twice. "
                "That is how private battles become shared ones, and shared battles are easier to win."
            ),
            p(
                f"Read more from {SERIES_LINK}, including "
                '<a href="/rebuild-your-life-after-a-difficult-year">How to Rebuild Your Life After a Difficult Year</a>, '
                "or find others who understand in the "
                '<a href="/community">WSF community</a>.'
            ),
        ],
    },
    # ------------------------------------------------------------------
    {
        "slug": "believe-in-your-potential",
        "title": "How to Believe in Your Potential When Life Makes You Doubt Yourself",
        "subtitle": "Self-doubt, comparison and changing direction: a realistic guide to growing into what you want next.",
        "excerpt": (
            "Your capacity to learn and grow is real, even on the days you doubt it. How to quiet comparison, "
            "set ambitions that fit your life, and keep growing without unrealistic promises."
        ),
        "seo": {
            "title": "How to Believe in Your Potential When You Doubt Yourself | Dear Sis,",
            "description": (
                "Self-doubt and comparison can make growth feel impossible. A realistic guide to believing in your "
                "potential, learning new things and changing direction at any stage."
            ),
        },
        "topics": ["personal-growth-wellbeing"],
        "poster_key": "dear-sis-potential",
        "content": [
            p(
                "You open your phone and within a minute you have seen someone your age launching a business, "
                "someone younger buying a home and someone you went to school with announcing a promotion. You "
                "close the app feeling a step behind, even though nothing in your own life changed in that minute. "
                "If you have had that sinking feeling, you are in good company."
            ),
            p(
                "Self-doubt has a way of turning \"I haven't done this yet\" into \"I can't do this\". This article "
                "is about separating the two, and about believing in your potential in a way that is encouraging "
                "but also honest about real life."
            ),
            poster(
                "dear-sis-potential",
                "A soft blush Women Shaping Futures poster with the words: Become obsessed with the fact that your "
                "potential is endless and your ability to grow is infinite. You can be anything and everything you "
                "want.",
                "From the Women Shaping Futures poster collection.",
            ),
            h2("What \"endless potential\" really means"),
            p(
                "The poster is deliberately bold, and its spirit matters: you are capable of far more growth than "
                "self-doubt suggests. It is also worth being honest about what it does not mean. Not every outcome "
                "is in anyone's control. Money, health, caring responsibilities, discrimination and plain luck all "
                "shape what is possible and how quickly."
            ),
            p(
                "Believing in your potential is not about pretending those things do not exist. It is about refusing "
                "to let them be the whole story. Your ability to learn, adapt, try again and find another route is "
                "real, and it does not run out with age. That is the part of the message worth holding on to."
            ),
            h2("Where self-doubt comes from"),
            p(
                "Self-doubt is often less about your actual ability and more about what you have absorbed: being "
                "told you were \"not a maths person\", being the only woman in the room, a failure that still "
                "stings, or simply growing up without seeing women like you doing what you want to do. Recognising "
                "where a doubt comes from can loosen its grip."
            ),
            reflect(
                "Reflection: question the doubt",
                "Next time a doubt appears, write it down and ask yourself:",
                "Is this a fact, or a prediction?",
                "Whose voice does this sound like?",
                "What would I say to a friend who said this about herself?",
                "What small piece of evidence suggests the opposite?",
            ),
            h2("Comparison: use it as information, not a verdict"),
            p(
                "Comparison is natural, but it is usually unfair. You are comparing your behind-the-scenes with "
                "someone else's highlights, often without knowing the support, money or years of quiet effort "
                "behind them. Instead of asking \"Why am I not there?\", try asking \"What exactly do I admire "
                "here, and do I actually want it?\" Sometimes the answer reveals a real ambition. Sometimes it shows "
                "you that you want something different."
            ),
            bullets(
                "Notice which accounts or conversations leave you feeling worse, and limit them for a while.",
                "Keep a note of your own progress so you have something real to compare against: who you were a "
                "year ago.",
                "Remember that timelines are not a race. Many women change direction, study or start something new "
                "later in life.",
            ),
            h2("Turn ambition into a next step"),
            p(
                "Big hopes can feel overwhelming because they are vague. Growth becomes more believable when it is "
                "broken into something you can start this month. You do not need a five-year plan. You need a "
                "direction and a first step."
            ),
            numbered(
                "Name the ambition in a single sentence, as specifically as you can.",
                "List what you would need to learn, try or change to move towards it.",
                "Pick the smallest item on that list and give it a date.",
                "Find one person who has done something similar and ask how they started.",
                "Review after a month. Keep what works, adjust what does not.",
            ),
            h2("It is never too late to learn or change direction"),
            p(
                "Changing direction can feel risky, especially when you have responsibilities or have invested years "
                "in one path. It helps to treat change as a series of experiments rather than a single leap: a "
                "short course, a side project, a conversation with someone in the field, volunteering or "
                "shadowing. Each one gives you information without asking you to bet everything at once. If your "
                "ambitions involve your career, the "
                '<a href="/career-hub">WSF Career Hub</a> and our <a href="/resources">resources</a> are a good '
                "place to begin, and <a href=\"/mentorship\">mentorship</a> can connect you with women who have "
                "made similar changes."
            ),
            quote("You don't have to believe you can do everything. Believe you can do the next thing, and do it."),
            h2("When growth feels slow"),
            p(
                "Some seasons are for building, and some are simply for holding steady. If you are caring for "
                "others, recovering from illness or getting through a hard time, growth may look like rest, "
                "patience or keeping things together. That still counts. Potential does not expire because it "
                "waited."
            ),
            h2("Dear Sis,"),
            p(
                "Your ability to grow is real, even on the days you cannot feel it. You may not be able to control "
                "every outcome, but you can keep learning, keep trying and keep choosing the next step. Over time, "
                "those steps add up to a life that looks more and more like yours."
            ),
            p(
                f"Read more from {SERIES_LINK}, including "
                '<a href="/rebuild-your-life-after-a-difficult-year">How to Rebuild Your Life After a Difficult Year</a>.'
            ),
        ],
    },
]
