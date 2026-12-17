from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
import random
import shutil
import uuid

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import desc, func
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import Comment, Follow, Like, Post, User

logger = logging.getLogger("bot_engine")

BACKEND_DIR = Path(__file__).resolve().parent.parent
BOT_PHOTOS_DIR = BACKEND_DIR / "bot_photos"
UPLOADS_DIR = BACKEND_DIR / "uploads"

ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MIN_BOT_POSTS_FLOOR = 200

NATURAL_CAPTIONS = [
    "Morning light hit just right today.",
    "Little moments worth capturing before the day gets busy.",
    "Weekend reset and a fresh perspective.",
    "Caught this frame on my walk earlier — couldn't resist sharing.",
    "Slowing down a bit and enjoying the view.",
    "Golden hour never disappoints.",
    "Minimal details, maximum calm.",
    "A quick snapshot from today's explore.",
    "Keep building, keep learning, keep sharing.",
    "Sometimes the simplest composition says the most.",
    "Chasing good light and quiet streets.",
    "New week, clean slate, steady progress.",
    "Always looking up for interesting patterns and textures.",
    "Grateful for small wins and good coffee.",
    "Captured mid-commute — city energy at its finest.",
    "Sharing a favorite frame from the archive.",
    "Fresh air and a clear headspace.",
    "Testing out a new angle today. What do you think?",
    "Color palette on point this afternoon.",
    "Work in progress — excited to see where this goes.",
    "Quiet corners are the best places to recharge.",
    "Every detail tells a small story.",
    "Late afternoon shadows hitting the pavement.",
    "Taking notes on what inspires me lately.",
    "Sunlit corners and good company.",
    "Another favorite frame from the weekend.",
    "Notice the little things around you today.",
    "Just appreciating how clean this turned out.",
]

NATURAL_TEXT_POSTS = [
    # --- SHORT POSTS (1–12 words: punchy reminders, check-ins, quick thoughts) ---
    "Reminder: consistency beats intensity almost every single time.",
    "Hope everyone's having a productive and calm day.",
    "Small progress is still progress.",
    "Rest is part of the work, not a reward after it.",
    "Clarity comes from action, not overthinking.",
    "Protect your focus like it's your most valuable asset.",
    "Done is almost always better than perfect.",
    "Drink some water and unclench your jaw.",
    "Your pace doesn't need to match anyone else's.",
    "Good habits compound quietly until one day they look effortless.",
    "Say no to good things so you have room for great ones.",
    "Start before you feel completely ready.",
    "A calm mind solves problems faster than a panicked one.",
    "Less noise, more signal.",
    "Celebrate the small wins nobody else sees.",
    "Energy management matters more than time management.",
    "If it won't matter in five years, don't spend five hours stressing over it.",
    "Simplicity is the hardest thing to build.",
    "Be patient with yourself while learning something new.",
    "Momentum is built one focused hour at a time.",
    "Silence is underrated in a noisy world.",
    "Keep showing up, especially on the boring days.",
    "Curiosity will take you further than motivation ever could.",
    "Your environment shapes your habits more than willpower.",
    "Slow down enough to notice what's actually working.",
    "Not every thought needs to be shared immediately.",
    "Action cures anxiety.",
    "Quality over speed, always.",
    "Take a break before your body forces you to.",
    "Focus on the next right step, not the entire staircase.",
    "Gratitude changes how the same day feels.",
    "Learn to enjoy the process, not just the outcome.",
    "Clear writing reflects clear thinking.",
    "Discipline is just remembering what you actually want.",
    "Don't confuse being busy with making progress.",
    "Step outside for five minutes if you're stuck.",
    "Make it easy to start and hard to quit.",
    "Every expert was once completely lost.",
    "Protect your mornings.",
    "Listen twice as much as you speak.",
    "Peace of mind is the real flex.",
    "Trust the work you've been putting in quietly.",
    "Consistency turns average effort into extraordinary results.",
    "You don't need a new Monday to reset your day.",
    "Keep things simple until complexity is actually required.",
    "Comparison is the fastest way to ruin good progress.",
    "Stay curious, stay humble.",
    "A good night's sleep fixes half of today's problems.",
    "Do one thing well instead of five things halfway.",
    "Your future self is watching what you prioritize today.",
    "Good vibes and steady progress to everyone reading this.",
    "Take pride in doing the basics properly.",
    "Growth rarely feels comfortable while it's happening.",
    "Leave things a little better than you found them.",
    "Focus on what you can control today.",
    "Unplug for an hour tonight. You won't miss anything important.",
    "Patience is a competitive advantage.",
    "Build things you'd actually want to use.",
    "Kindness costs nothing and changes everything.",
    "Keep learning, keep building.",
    "Some days survival is the win, and that's okay.",
    "Deep work requires deep quiet.",
    "Ask better questions to get better answers.",
    "Don't let yesterday's miss ruin today's streak.",
    "Master the fundamentals first.",
    "Progress hides in daily routines.",
    "Make room for boredom; that's where good ideas start.",
    "Stay hydrated and keep moving forward.",
    "Not everything needs a hot take.",
    "Small adjustments lead to massive shifts over time.",
    "Take things one task at a time today.",
    "Your attention is your life.",
    "Quiet confidence speaks the loudest.",
    "Finish what you start before chasing the next shiny idea.",
    "Be kind to people who are still figuring it out.",
    "A clear desk helps a cluttered mind.",
    "Value your time and others will too.",
    "Keep your standards high and your ego low.",
    "Today is a good day to simplify something.",
    "Progress over perfection, every single day.",
    "Good energy is contagious.",
    "Take a deep breath and reset.",
    "Show up fully wherever you are.",
    "Work hard in silence, stay grounded in public.",
    "You're probably doing better than you think.",
    "Make today count without burning out.",
    "Less scrolling, more creating.",
    "Simplicity scales.",
    "Stay consistent even when nobody is clapping.",
    "A fresh perspective changes everything.",
    "Keep your circle small and your intentions clear.",
    "Focus on depth, not just surface-level speed.",
    "Rest well tonight so tomorrow feels lighter.",
    "One good decision leads to another.",
    "Gratitude turns enough into plenty.",
    "Keep your curiosity alive.",
    "Step back and look at the bigger picture.",
    "Start small, stay steady.",
    "Wishing everyone a smooth and stress-free week ahead.",
    "Just keep going.",

    # --- MEDIUM POSTS (13–30 words: questions, observations, relatable insights, practical tips) ---
    "What's one small habit that noticeably improved your week?",
    "Shipping small improvements daily adds up faster than waiting for perfection.",
    "Taking a short walk without headphones resets focus better than another coffee.",
    "Curious what everyone here is working on or learning this month.",
    "Good design feels obvious only after someone spent hours simplifying it.",
    "Bookmarking ideas is easy; revisiting and finishing one is the real superpower.",
    "What's a book, podcast, or video you've revisited more than once because it stuck with you?",
    "The best productivity hack I've found lately is simply putting my phone in another room for two hours.",
    "Funny how the task we procrastinate on for three days usually takes twenty minutes once we start.",
    "What's something you used to overcomplicate that you now keep super simple?",
    "Learning in public feels uncomfortable at first, but it attracts the right people and better feedback.",
    "If you're feeling overwhelmed today, write down the top three things that actually matter and ignore the rest.",
    "Notice how much lighter your mind feels when you clear out open tabs—both on your browser and in your head.",
    "What's one piece of advice you ignored when you were younger that makes complete sense now?",
    "Half of problem-solving is just explaining the issue out loud slowly enough to spot the flaw.",
    "Sunday evenings feel so much calmer when you already know your top priority for Monday morning.",
    "What's your go-to way to unwind after a long day without staring at another screen?",
    "People rarely remember how fast you finished something, but they always remember how reliable you were.",
    "Writing things down immediately frees up mental RAM you didn't realize was being used.",
    "What's a small daily luxury you refuse to skip, no matter how busy life gets?",
    "The gap between knowing what to do and actually doing it is where all real growth happens.",
    "Sometimes the smartest move isn't pushing harder—it's stepping back to make sure you're heading in the right direction.",
    "What's one skill you think everyone should learn regardless of their career path?",
    "A clean workspace doesn't guarantee great work, but it removes a lot of unnecessary friction.",
    "Notice who feels energizing to talk to versus who leaves you drained—pay attention to that signal.",
    "What's the best thing that happened to you this week, big or small?",
    "Most breakthroughs look like nothing is happening right up until everything clicks at once.",
    "Saying 'let me think about that and get back to you' saves you from so many unnecessary commitments.",
    "What's a hobby you picked up purely for fun with zero pressure to be good at it?",
    "Your calendar reflects your real priorities much more honestly than your to-do list ever will.",
    "Taking ten minutes at the end of the day to tidy up makes tomorrow morning feel effortless.",
    "What's one myth in your field or industry that people still repeat all the time?",
    "Good communication isn't using big words; it's making sure the other person leaves with zero confusion.",
    "When you're stuck on a tough decision, ask yourself which option you'd respect yourself more for choosing.",
    "What's a recent change in your routine that gave you way more energy than expected?",
    "It's wild how much you can get done in 45 minutes of uninterrupted focus with notifications turned off.",
    "The older I get, the more I appreciate people who are direct, kind, and easy to work with.",
    "What's something you're currently unlearning that used to hold you back?",
    "If a system only works when you have maximum willpower, it's not a sustainable system.",
    "Celebrating other people's wins genuinely makes the internet a much better place to spend time.",
    "What's one thing you wish more people understood about the work you do?",
    "Never underestimate the power of a solid routine when life starts feeling chaotic.",
    "Sometimes you don't need more information—you just need to apply what you already know.",
    "What's your favorite way to spend a slow Saturday morning with nowhere to be?",
    "The best projects usually start as small experiments nobody expected much from.",
    "Pay attention to what you naturally gravitate toward when nobody is telling you what to do.",
    "What's a small purchase under ₹1,000 or $20 that genuinely improved your daily life?",
    "Building trust takes months of small, consistent actions and only one careless shortcut to break.",
    "Getting outside in natural sunlight within an hour of waking up changes your entire energy curve.",
    "What's one topic you could happily talk about for an hour without any preparation?",
    "Don't measure your Chapter 2 against someone else's Chapter 20.",
    "A short handwritten checklist on paper still beats half the complicated apps on my phone.",
    "What's a lesson you learned the hard way that saved you time later on?",
    "Being willing to look like a beginner is the entry fee for getting good at anything.",
    "If you're having an off day, lower the bar to just showing up and doing the bare minimum.",
    "What's the most underrated habit for staying calm under pressure?",
    "Good ideas rarely show up while you're refreshing a feed—they show up when your mind has room to wander.",
    "Make your environment support your goals so you don't have to rely on mood every day.",
    "What's one project you've been putting off that you could spend 15 minutes on today?",
    "The best conversations happen when nobody is waiting for their turn to talk.",
    "Keeping a simple log of what you accomplished each week prevents that 'where did the time go' feeling.",
    "What's a movie, album, or book that always puts you in a better mood?",
    "Simplicity isn't about having less—it's about removing what gets in the way.",
    "When everything feels urgent, nothing actually is. Pick one thing and finish it.",
    "What's one boundary you set recently that immediately improved your peace of mind?",
    "You learn way more from building one real thing from scratch than reading ten tutorials.",
    "A 20-minute nap or quiet rest beats forcing yourself through two hours of foggy work.",
    "What's something small that instantly makes your day better whenever it happens?",
    "Consistency doesn't mean never missing a day; it means never letting one miss turn into two.",
    "The way you talk to yourself during setbacks matters way more than how you celebrate wins.",
    "What's a tool or shortcut you discovered recently that saved you hours of manual work?",
    "Slow mornings set a completely different tone for the rest of the day.",
    "If you can't explain something simply, you probably don't understand it deeply enough yet.",
    "What's one goal you're quietly working toward right now without announcing it everywhere?",
    "Giving yourself permission to pivot is a sign of self-awareness, not failure.",
    "Good habits feel boring in the moment and magical six months later.",
    "What's the best advice someone gave you this year?",
    "Sometimes the most productive thing on your list is finally deleting tasks you know you'll never do.",
    " Surround yourself with people who make growth feel normal and drama feel exhausting.",
    "What's a local spot, cafe, or route you never get tired of visiting?",
    "Real confidence comes from keeping the promises you make to yourself when nobody is watching.",
    "Taking notes in your own words forces your brain to actually process what you're reading.",
    "What's one thing you're looking forward to over the next few weeks?",
    "Don't wait for inspiration to strike—set a timer for ten minutes and let momentum take over.",
    "The best feedback comes from people who genuinely want to see you improve.",
    "What's a simple meal or drink you never get tired of making at home?",
    "Clutter on your screen slows down your thinking more than you notice.",
    "Every big milestone is really just a pile of ordinary days stacked together.",
    "What's one habit you dropped that gave you back a surprising amount of time?",
    "Listening without immediately trying to fix things is one of the best ways to support someone.",
    "If you're stuck between two choices, pick the one that teaches you more.",
    "What's a small win from this past week that you're proud of?",
    "True focus feels effortless once you get past the first ten minutes of resistance.",
    "Be careful whose advice you take—make sure they actually live the way you want to live.",
    "What's something you're grateful for today that you used to take for granted?",
    "Clean code, clean writing, and clean design all come from the same habit: editing ruthlessly.",
    "A peaceful routine beats an exciting lifestyle that leaves you constantly exhausted.",
    "What's one question you wish people asked each other more often?",
    "Never be embarrassed about caring deeply about your craft.",
    "Here's your reminder to step back, breathe, and acknowledge how far you've already come.",
    "What's one thing you want to finish before this month wraps up?",
    "Good things take time to build properly—don't rush the foundation.",
    "The best way to learn faster is to share what you're figuring out along the way.",
    "What's a small change you made to your workspace that made a huge difference?",
    "Protect your energy from conversations that go in circles without solving anything.",
    "Taking care of your health is the highest-ROI habit you'll ever build.",
    "What's a quote or line that has stayed with you for years?",
    "Focus on making today 1% smoother than yesterday.",
    "Sometimes clarity only shows up after you start moving in one direction.",
    "What's your favorite way to recharge over the weekend?",
    "Don't underestimate how much can change in six months of steady, focused effort.",
    "The best teams communicate clearly, own their mistakes fast, and keep things moving.",
    "What's one thing you learned this week that surprised you?",
    "Keep building, keep refining, and trust that the right people will notice.",
    "A calm response in a tense moment is a true superpower.",
    "What's a simple rule you follow to keep your days organized?",
    "You don't have to figure out the whole year today—just focus on this week.",
    "Good energy, clear priorities, and steady execution go a long way.",
    "What's one thing that always helps you get out of a creative rut?",
    "Make space for quiet thinking every single day, even if it's just ten minutes.",
    "Appreciate the people who check in on you without needing anything.",
    "What's a skill you're currently practicing that still feels awkward?",
    "Long-term thinking automatically filters out half of your short-term stress.",
    "Keep your systems simple enough that you can stick to them on your busiest days.",
    "What's one thing you're excited to improve over the next few months?",
    "Progress isn't always loud—sometimes it just looks like staying steady.",
    "Take a moment today to appreciate how much easier things feel now compared to a year ago.",
    "What's the most helpful thing you've read online lately?",
    "Good habits are built through repetition, not rare bursts of motivation.",
    "Stay focused on your lane and let your work speak for itself.",
    "What's a small ritual that signals to your brain that the workday is officially over?",
    "The cleanest solutions are usually the ones where you removed unnecessary steps.",
    "Never stop being curious about how things actually work under the hood.",
    "What's one thing you'd tell someone just starting out in your field?",
    "Rest guilt-free when you need it—burnout doesn't earn extra points.",
    "Small, thoughtful details are what separate forgettable work from memorable work.",
    "What's something you've changed your mind about over the past couple of years?",
    "Keep your head down, stay kind, and keep refining your craft.",
    "A little bit of structure gives you way more freedom than winging every day.",
    "What's one goal that feels slightly intimidating right now, in a good way?",
    "Consistency is simply showing up with the same care whether anyone is watching or not.",
    "Step outside, get some fresh air, and give your eyes a break from screens.",
    "What's a lesson from a past mistake that you're actually thankful for now?",
    "Building momentum starts with keeping one small promise to yourself each morning.",
    "Focus on progress you can sustain, not sprints that leave you drained for days.",
    "What's something simple you're looking forward to later today?",
    "Great things rarely happen overnight, even when they look sudden from the outside.",
    "Keep learning at your own pace and ignore the noise.",
    "Wishing everyone a focused, steady, and rewarding rest of the week.",
    "Sometimes the best reset is closing every tab and starting fresh with one clear priority.",

    # --- LONG POSTS (31–85+ words: mini-reflections, storytelling, structured takeaways, deep observations) ---
    "One of the biggest shifts in how I approach work happened when I stopped measuring days by how tired I felt and started measuring them by what actually moved forward. Being busy all day with messages, tweaks, and context-switching feels productive in the moment, but two hours of quiet, uninterrupted focus on one real task beats eight hours of scattered effort every single time.",
    "Whenever I feel stuck on a project or decision, I've noticed it's rarely because I lack information. Almost always, it's because I'm trying to solve five steps ahead instead of just doing the obvious first step right in front of me. Once you start moving, half the hypothetical problems you were worrying about disappear on their own.",
    "We underestimate how much our physical environment shapes our daily habits. If your phone is within arm's reach, you'll check it without thinking. If your workspace is cluttered, starting feels heavier than it needs to be. Small adjustments—like keeping water on your desk, silencing non-urgent alerts, and setting up your tools the night before—remove friction before willpower even enters the picture.",
    "There's a quiet satisfaction in building something slowly and properly without rushing to show it off before it's ready. Social media makes it feel like everyone is shipping overnight breakthroughs, but behind almost every solid project is months of boring debugging, rewriting, and refining details nobody else ever notices. Keep trusting the slow work.",
    "If you're learning something new right now and feel like nothing is sticking, give yourself a break. Confusion isn't a sign that you're bad at it—it's literally what your brain feels like while building new connections. Keep practicing in small daily sessions, revisit the basics when things feel shaky, and give time a chance to do its job.",
    "I used to think good time management meant packing every hour of the day with tasks. Turns out, leaving deliberate white space in your schedule is what keeps everything from collapsing the moment an unexpected problem pops up. Margin isn't wasted time; it's what gives you room to think clearly and handle surprises without stress.",
    "Notice the difference between consuming content and actually creating something. Reading ten articles, watching tutorials, and saving threads feels like progress, but real understanding only locks in when you close the tabs and try building, writing, or solving something from scratch. Even a messy first attempt teaches you more than passive scrolling ever will.",
    "A few years ago, I thought saying yes to every opportunity was the smartest way to grow. Now I realize that every yes is an automatic no to your focus, your energy, and the projects that actually matter long-term. Being selective isn't selfish—it's how you make sure you show up fully for the things you actually commit to.",
    "When a project starts feeling overwhelming, break it down until the next step feels almost ridiculously easy. Don't put 'finish the whole report' or 'build the entire feature' on your list. Write down 'outline three headings' or 'set up the folder structure.' Momentum loves small, clear targets you can knock out in fifteen minutes.",
    "The people I admire most aren't the ones who never make mistakes—they're the ones who stay calm when things go sideways, own the issue without making excuses, and focus immediately on fixing it. That kind of steady reliability is rare, and it builds more trust than perfection ever could.",
    "Taking a real break means stepping away completely, not switching from a big screen to a small screen while still thinking about work. Go for a walk, make tea, stretch, or sit quietly for ten minutes. Your brain keeps connecting dots in the background when you stop forcing it to grind.",
    "It's fascinating how much clearer life feels when you audit where your attention goes for just three days. Most of our daily stress comes from worrying about things we can't control or reacting to notifications that don't actually matter. Reclaiming even one quiet hour a day changes your mood, your output, and your patience.",
    "Good craftsmanship in any field comes down to caring about the parts people don't immediately see. Whether it's clean code under the hood, thoughtful structure in a document, or patience in how you explain something to a beginner, those invisible choices are what make the final result feel effortless.",
    "You don't need a massive life overhaul to change your trajectory. Pick two or three anchor habits—like sleeping at a consistent time, moving your body daily, and protecting ninety minutes for deep work—and stick with them for ninety days. Everything else tends to fall into place around a strong foundation.",
    "Sometimes we hold onto old goals simply because we announced them or invested time in them months ago, even when they no longer fit who we are. Giving yourself permission to drop what no longer aligns isn't quitting; it's clearing space for work that genuinely excites you now.",
    "One of the most underrated skills in both work and life is knowing how to ask clear, thoughtful questions. Instead of saying 'this doesn't work,' explaining what you tried, what you expected, and where things diverged saves everyone hours of back-and-forth and helps you spot the answer yourself half the time.",
    "Look back at something you struggled with a year ago that you now handle without even thinking twice. It's easy to stay zoomed in on what isn't finished yet and completely forget how much progress you've already locked in. Take thirty seconds today to give yourself credit for how far you've come.",
    "The best routines are flexible enough to survive a chaotic week. If your habit requires ideal conditions, zero interruptions, and peak energy, it won't last past Wednesday. Design a 'minimum viable version' of your daily habits so even on your busiest days, you keep the streak alive.",
    "Clarity is contagious. When you take the extra ten minutes to organize your thoughts, remove jargon, and structure what you're sharing, people immediately engage better. Whether you're writing an email, building a product, or leading a discussion, making things easy to understand is one of the highest forms of respect.",
    "Most overnight success stories are actually five-year stories where nobody was paying attention during the first four years. If you're in the quiet building phase right now—learning, experimenting, fixing bugs, and refining your craft—keep going. That unseen groundwork is what holds everything up later.",
    "I've started ending each workday by writing down the single most important task for tomorrow morning before shutting down. It takes less than two minutes, completely stops my brain from rehearsing to-do lists at night, and eliminates that morning hesitation of wondering where to begin.",
    "There is a huge difference between perfectionism and high standards. High standards push you to refine your work, learn from feedback, and deliver something solid. Perfectionism keeps you stuck tweaking fonts or rewriting lines forever so you never have to risk putting your work out into the world.",
    "Whenever you feel drained, check the basics before assuming something is deeply wrong: Have you had enough water? Did you sleep properly? Have you been sitting indoors staring at a screen for six hours straight? Half the time, our mood is just a physical signal asking for basic care.",
    "Learning how to work calmly alongside uncertainty is a superpower. You rarely have all the answers before starting a meaningful project, a new role, or a big life change. You figure out the map by walking the terrain—one honest experiment and adjustment at a time.",
    "Great communities online aren't built by loud algorithms; they're built by real people sharing honest lessons, asking thoughtful questions, and encouraging others without expecting anything back. Always appreciate the corners of the internet that still feel human and constructive.",
    "If you want to get noticeably better at anything this year, keep a simple log of what you're practicing and what you noticed each session. Reflection turns raw repetition into deliberate improvement. Without it, it's easy to repeat the exact same habits for months without leveling up.",
    "We often overestimate what we can accomplish in a single weekend sprint and wildly underestimate what happens when we show up for forty-five minutes every weekday for six months. Slow, steady cadence protects your energy and produces work you can actually stand behind.",
    "One of the best communication habits you can build is summarizing what you understood before jumping into a solution. 'Just to make sure we're on the same page, here's what I'm hearing...' prevents misunderstandings early and saves hours of rework later.",
    "Your attention is constantly being bid on by apps, headlines, and endless updates that feel urgent for five minutes and irrelevant by tomorrow. Deciding intentionally where your focus goes each morning is one of the simplest ways to feel back in control of your day.",
    "Don't underestimate the value of finishing small projects completely. Going through the full cycle—from rough idea to messy middle to polished final version—builds a level of confidence and practical intuition that half-finished experiments never give you.",
    "Sometimes the kindest thing you can do for your future self is clean up loose ends today. Reply to that message you've been putting off, organize that folder, or finish that small task sitting on your list. Mental clutter disappears the moment you close open loops.",
    "When you surround yourself with curious, grounded people who care about what they're building, your baseline standards naturally rise without you forcing it. Pay attention to the environments that bring out your sharpest thinking and your calmest energy.",
    "I used to wait until I had a huge block of two or three free hours before touching deep creative or technical work. Once I realized how much real progress fits into focused thirty-minute pockets, my weeks opened up completely. Don't wait for ideal conditions—use the time you have.",
    "Every tool, framework, or productivity system is ultimately just a supporting actor. What actually drives results is clear thinking, consistent execution, and the willingness to keep iterating when the first version feels clunky. Keep the setup simple and focus on the work itself.",
    "If you're navigating a busy season right now, remember that not every ball you're juggling is made of glass. Some tasks are rubber—they'll bounce just fine if you set them down for a few days while you protect your health, your sleep, and your top priorities.",
    "The fastest way to deepen your understanding of any topic is to try teaching it clearly to someone else. Every gap in your logic shows up immediately when you have to explain how the pieces connect without hiding behind buzzwords.",
    "Notice how rare it is to regret taking a walk, reading a few chapters of a good book, having an unhurried conversation, or going to bed on time. The habits that feel quietest in the moment are usually the ones that leave you feeling best afterward.",
    "Building anything worthwhile involves a lot of unglamorous maintenance—cleaning up edge cases, revisiting fundamentals, and keeping systems tidy so they don't break under pressure. Take pride in doing the quiet maintenance well; it's what keeps everything running smoothly.",
    "When you're comparing your progress to people online, remember you're seeing their highlight reel after months of edits, retries, and behind-the-scenes help. Stay focused on your own trajectory, measure yourself against where you were six months ago, and keep moving steadily.",
    "Starting the day without immediately checking notifications gives your brain a chance to set its own agenda before the rest of the world chimes in. Even fifteen quiet minutes with coffee, tea, or a notebook makes the entire day feel more intentional.",
    "Good judgment mostly comes from experience, and experience mostly comes from making small, reversible mistakes early on. Don't let the fear of getting something wrong keep you on the sidelines—treat every attempt as data you can use next time.",
    "There's something deeply grounding about offline hobbies where nothing needs to be photographed, tracked, or optimized. Cooking a meal from scratch, fixing something with your hands, riding with no destination, or reading paper pages reminds you to actually be present.",
    "Whenever a problem feels tangled, write down everything you know on a blank sheet of paper. Getting thoughts out of your head and onto a page lets you look at them objectively instead of letting them loop endlessly in the background.",
    "Consistency doesn't require robotic perfection. It just means having a clear baseline you return to after travel, busy deadlines, or off days. Resilience is built in how smoothly you reset, not in never slipping up.",
    "If someone shares an idea or early draft with you, start by looking for what's working before pointing out what needs fixing. Constructive feedback lands ten times better when the other person knows you actually understood what they were trying to build.",
    "We spend so much energy trying to optimize tiny details while ignoring the big levers that account for eighty percent of our results. Before tweaking the edges, make sure the core fundamentals—sleep, focus, clear priorities, and consistent output—are actually solid.",
    "One of the best feelings is hitting a flow state where time slows down and you're completely absorbed in solving a problem or creating something. You can't force flow on command, but you can invite it by removing distractions and sticking with one task past the initial friction.",
    "Life gets noticeably calmer when you stop needing immediate closure on everything. Some questions take months of living and experimenting to answer properly. Stay patient, keep doing good work today, and let clarity unfold at its own pace.",
    "Whether you're building software, writing, studying, or growing a project from scratch, remember that every polished result started as a rough version someone had the courage to begin. Keep showing up, keep refining, and enjoy the process along the way.",
    "Here's to a week built on steady focus, realistic expectations, good conversations, and enough rest to actually enjoy what you're working toward. Take things one step at a time and keep moving forward.",

    # --- EXTRA VARIETY: REFLECTIVE, CONVERSATIONAL & PRACTICAL MIX (100 more rows to hit 400 total) ---
    "A quick check-in: how is your energy holding up this week?",
    "Sometimes the smartest productivity tool is simply turning off Wi-Fi for an hour.",
    "What's one small thing you did today that your future self will thank you for?",
    "Good ideas need room to breathe—stop filling every quiet minute with background noise.",
    "The way you start your morning quietly shapes how you handle stress all afternoon.",
    "Not every hobby needs to turn into a side hustle. Some things are meant purely for joy.",
    "What's a book you recommend to almost everyone who asks?",
    "Real growth often looks like quietly outgrowing habits that used to feel normal.",
    "Take ten minutes today to clean up your downloads folder or desktop—instant mental clarity.",
    "Why do the best ideas always arrive right when you're in the shower or halfway through a walk?",
    "Consistency is built in the quiet moments when you choose your long-term goal over short-term comfort.",
    "What's one thing you're learning right now purely out of curiosity?",
    "A simple thank-you message sent out of nowhere can make someone's entire week.",
    "When you feel scattered, narrow your focus down to the next thirty minutes only.",
    "Quality sleep isn't a luxury—it's the foundation for patience, memory, and good decisions.",
    "What's a small habit that took you less than a week to build and stuck ever since?",
    "Don't let perfectionism disguise itself as 'just doing a little more research.' Start building.",
    "Funny how stepping away from a bug or tough problem for twenty minutes solves it faster than staring at the screen.",
    "What's your favorite way to celebrate finishing a big project?",
    "Protect your peace by not explaining yourself to people committed to misunderstanding you.",
    "A tidy inbox and a short to-do list make Monday mornings feel surprisingly manageable.",
    "What's one skill you picked up on your own that ended up being super useful?",
    "The best collaborations happen when everyone cares more about the outcome than taking credit.",
    "Reminder to stretch your shoulders, drink a glass of water, and look away from your monitor for a minute.",
    "What's a place you visited once that you still think about randomly?",
    "Momentum doesn't require giant leaps—just refusing to stay completely still.",
    "Sometimes the biggest upgrade to your routine is subtracting one thing that drains you.",
    "What's a piece of tech or everyday gear you've used for years without wanting to replace?",
    "Patience with others becomes much easier when you practice patience with yourself first.",
    "Clear boundaries create healthier friendships, better work, and calmer weekends.",
    "What's something simple you've been enjoying lately that has nothing to do with work?",
    "You don't need to have a five-year master plan to take a solid step forward today.",
    "Good storytelling isn't about dramatic twists—it's about honest details people recognize immediately.",
    "What's the most useful shortcut or trick you've learned this year?",
    "Notice how much lighter life feels when you stop carrying resentment over small things.",
    "Focus on building skills that compound over decades, not tricks that fade in six months.",
    "What's a routine you follow on Sundays to reset for the week ahead?",
    "Confidence grows every time you survive something you used to think you couldn't handle.",
    "Keep your workspace comfortable, your notes simple, and your priorities crystal clear.",
    "What's one thing you wish was taught properly in school?",
    "Silence between friends is the real test of how comfortable you are around each other.",
    "Take pride in being the person who follows through without needing constant reminders.",
    "What's a song or playlist you always put on when you need to lock in and focus?",
    "Small acts of discipline build self-respect faster than big promises ever will.",
    "Don't rush through today just to get to the weekend—find something good in this afternoon.",
    "What's one misconception people often have when they first start learning your craft?",
    "A calm mind is your best filter against bad decisions and unnecessary drama.",
    "Keep experimenting until you find a workflow that fits your brain instead of forcing someone else's template.",
    "What's the best advice you've ever received about handling setbacks?",
    "Gratitude isn't ignoring problems; it's remembering what's still steady while you solve them.",
    "When you're tired, learn to rest—not quit.",
    "What's one small detail in design or everyday objects that you always appreciate?",
    "Consistent effort in the right direction beats frantic sprints in ten directions at once.",
    "Make time this week for a conversation with no agenda and no clock-watching.",
    "What's a habit you're trying to be more consistent with this month?",
    "Simplicity requires confidence; complexity is often just a cover for uncertainty.",
    "Step back when you feel frustrated—perspective rarely shows up when you're zoomed all the way in.",
    "What's one thing you're genuinely proud of figuring out on your own?",
    "Good energy starts with taking care of your body, your sleep, and your headspace.",
    "Don't underestimate how far ten focused minutes a day can take you over a year.",
    "What's a topic you've gone down a rabbit hole reading about recently?",
    "The best mentors don't give you all the answers—they ask the questions that unlock your own thinking.",
    "Keep things honest, keep things practical, and keep moving at a sustainable pace.",
    "What's one change in your daily environment that helped you focus better?",
    "Being reliable is one of the easiest ways to stand out in any room.",
    "Take a moment to appreciate the quiet days when nothing dramatic happens.",
    "What's a small ritual that makes your mornings feel less rushed?",
    "Every time you choose focus over distraction, you're training your brain for deeper work.",
    "Surround yourself with ideas that challenge you and people who ground you.",
    "What's something you used to stress over that feels completely manageable now?",
    "Clean execution always beats complicated plans that never leave the notebook.",
    "Remember to celebrate how consistent you've been, even if the big milestone is still ahead.",
    "What's one book, film, or talk that shifted how you look at things?",
    "Steady progress feels slow in weeks and unstoppable in years.",
    "Give yourself credit for showing up on the days when motivation was nowhere to be found.",
    "What's a simple habit that keeps your mind clear during busy weeks?",
    "Good work speaks softly at first, then echoes for a long time.",
    "Pause, breathe, and check whether what you're stressing over actually deserves your energy.",
    "What's one thing you're looking forward to learning next?",
    "Build a life and routine you don't constantly feel the need to escape from.",
    "Notice the people who show up consistently—those are your real anchors.",
    "What's a small win from today that deserves a quick nod before you log off?",
    "Keep refining your basics; mastery is just fundamentals done with precision.",
    "A slower, more intentional pace lets you actually enjoy what you're building.",
    "What's one tip you'd give to someone trying to stay consistent with a new habit?",
    "Clear goals, minimal distractions, and patient execution—keep it simple.",
    "Rest your eyes, stretch your back, and step away from the feed for a bit.",
    "What's something you've built or finished recently that made you smile?",
    "Stay grounded, stay curious, and keep learning something new every week.",
    "The best days usually combine a little focused work, a little movement, and plenty of calm.",
    "What's one thing you're intentionally saying no to this month?",
    "Progress hides in the daily choices nobody applauds.",
    "Take care of your energy first—everything else runs better when you're well-rested.",
    "What's a question you love asking when getting to know someone new?",
    "Keep building quietly and let the results introduce themselves.",
    "A peaceful mind makes even ordinary days feel rich.",
    "What's one small improvement you made this week that you want to keep?",
    "Focus on depth over noise, substance over hype, and steady steps over shortcuts.",
    "Here's to finishing the week strong without sacrificing your peace of mind.",
    "Keep showing up—your future self is already benefiting from the work you're putting in today.",
]

NATURAL_COMMENTS = [
    # Photography, Visuals & Composition
    "Love this shot!",
    "Clean work 🙌",
    "So crisp! 👌",
    "Really like the composition here",
    "The lighting on this is unreal",
    "Nice capture!",
    "The color grading on this is top notch",
    "Frames like this always catch my eye",
    "Great depth of field on this one",
    "That angle makes all the difference",
    "Everything about the framing feels so balanced",
    "The contrast and tones here are super clean",
    "Caught the exact right moment",
    "Love how natural the lighting looks here",
    "Such a clean perspective, really well shot",
    "The details in the shadows are crazy good",
    "Sharp focus and great vibes overall",
    "This looks straight out of a magazine",
    "Hard to scroll past a shot this good",
    "The colors pop without feeling overedited",
    "Really digging the aesthetic on this post",
    "Super clean execution from start to finish",
    "That background blur works so well here",
    "You really nailed the exposure on this",
    "Minimal, sharp, and super easy on the eyes",

    # Helpful, Informative & Value-Driven
    "Super helpful, thanks for sharing",
    "Great perspective",
    "Bookmarked this",
    "Thanks for posting this!",
    "Saving this for later",
    "Wish I had seen this breakdown earlier",
    "Explained so clearly without any fluff",
    "Definitely coming back to reference this later",
    "This clears up so much confusion, appreciate it",
    "Practical, straight to the point, and super useful",
    "Every single point here makes total sense",
    "Needed this exact tip today, thank you!",
    "One of the clearest explanations I've come across",
    "Taking notes on this right now 📝",
    "Really appreciate you breaking this down step by step",
    "Simple advice that actually works in practice",
    "This is the kind of value I follow for",
    "Glad I stumbled across this post today",
    "Super insightful, gave me a fresh way to think about it",
    "Saved me a ton of trial and error, thanks!",
    "Well put together and easy to digest",
    "More people need to see this",
    "Sharing this with a friend who needs it",
    "Solid breakdown, no wasted words",
    "Quality information as always",

    # Agreement, Relatability & Engagement
    "Couldn't agree more",
    "Totally relatable",
    "Spot on 👏",
    "This hits way too close to home",
    "Facts. Plain and simple.",
    "You said what everyone was thinking",
    "100% this, couldn't have said it better myself",
    "Been saying this for ages, glad someone posted it",
    "Every word of this is on point",
    "This right here is the real takeaway",
    "Honestly, more people need to hear this",
    "So true, learned this the hard way",
    "Felt this one immediately",
    "Hard agree on every single point",
    "You really summed it up perfectly",
    "The accuracy here is wild",
    "Nothing but truth in this post",
    "Yep, this is the exact mindset shift needed",
    "Finally someone put this into words",
    "Couldn't have phrased it any better",

    # Appreciation, Encouragement & Community Vibe
    "This made my day",
    "Always enjoy seeing your updates",
    "Looking great!",
    "Keep up the awesome work!",
    "Your consistency really shows",
    "Always bringing good energy to the feed",
    "Love seeing the progress over time",
    "Never disappoints, great stuff as usual",
    "You make it look effortless",
    "Big fan of what you're building here",
    "Always look forward to your posts",
    "The effort behind this definitely shows",
    "Killing it lately, keep going! 🔥",
    "Just the kind of positivity needed on the timeline",
    "Respect the dedication that goes into this",
    "Your content always stands out in the best way",
    "So good to see things coming together like this",
    "Rooting for you, keep sharing the journey!",
    "Quality over quantity every single time",
    "Love the passion behind your work",

    # General Positive Reactions & Aesthetics
    "Solid post 💯",
    "Awesome vibe!",
    "Simple and super clean",
    "Everything about this just works",
    "Pure quality right here",
    "Such a good vibe overall",
    "Clean, minimal, and effective",
    "The attention to detail really stands out",
    "Low-key one of your best posts yet",
    "Just effortless style all around",
    "Really liking the direction of these recent posts",
    "Short, sweet, and right on target",
    "Fresh perspective, love to see it",
    "Smooth execution all the way through",
    "This deserves way more attention",
    "No notes, just solid work all around",
    "The whole vibe of this post is immaculate",
    "Super refreshing to see on my feed today",
    "Cleanest thing I've seen all day",
    "Definitely one for the favorites folder",
]


def list_bot_photos() -> list[Path]:
    """Dynamically scan backend/bot_photos/ for supported image/GIF files."""
    if not BOT_PHOTOS_DIR.exists():
        return []
    return sorted(
        path
        for path in BOT_PHOTOS_DIR.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in ALLOWED_PHOTO_EXTS
    )


def copy_photo_to_uploads(source_photo: Path) -> tuple[str, str]:
    """Copy a photo from bot_photos/ to uploads/ with a UUID name, preserving original."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    ext = source_photo.suffix.lower()
    media_type = "gif" if ext == ".gif" else "image"
    stored_name = f"{uuid.uuid4().hex}{ext}"
    shutil.copy2(source_photo, UPLOADS_DIR / stored_name)
    return f"/uploads/{stored_name}", media_type


def pick_random_bot_ids(
    db: Session, count: int, exclude_ids: set[int] | None = None
) -> list[int]:
    """Sample random bot IDs via indexed range probes without loading 100k rows."""
    bounds = (
        db.query(func.min(User.id), func.max(User.id))
        .filter(User.is_bot.is_(True))
        .first()
    )
    if not bounds or bounds[0] is None or bounds[1] is None:
        return []

    min_id, max_id = int(bounds[0]), int(bounds[1])
    excluded = exclude_ids or set()
    picked: list[int] = []
    seen = set(excluded)
    attempts = 0
    max_attempts = max(count * 5, 25)

    while len(picked) < count and attempts < max_attempts:
        attempts += 1
        probe = random.randint(min_id, max_id)
        row = (
            db.query(User.id)
            .filter(User.is_bot.is_(True), User.id >= probe)
            .order_by(User.id.asc())
            .first()
        )
        if row and row[0] not in seen:
            seen.add(row[0])
            picked.append(int(row[0]))

    return picked


def get_creator_ids(db: Session) -> list[int]:
    """Fetch IDs of the active posting bot creators (expected ~65 rows)."""
    rows = (
        db.query(User.id)
        .filter(User.is_bot.is_(True), User.can_post.is_(True))
        .all()
    )
    return [int(r[0]) for r in rows]


def publish_bot_post_for_user(
    db: Session,
    user_id: int,
    created_at: datetime | None = None,
    allow_text_fallback: bool = True,
    source_photo: Path | None = None,
) -> Post:
    """Create a post for a bot, copying any chosen photo into backend/uploads/."""
    chosen_photo = source_photo
    if chosen_photo is None:
        photos = list_bot_photos()
        if photos:
            chosen_photo = random.choice(photos)

    if chosen_photo is not None:
        media_url, media_type = copy_photo_to_uploads(chosen_photo)
        post = Post(
            user_id=user_id,
            caption=random.choice(NATURAL_CAPTIONS),
            media_url=media_url,
            media_type=media_type,
            original_filename=chosen_photo.name,
        )
    elif allow_text_fallback:
        post = Post(
            user_id=user_id,
            caption=random.choice(NATURAL_TEXT_POSTS),
            media_url=None,
            media_type="text",
            original_filename=None,
        )
    else:
        raise RuntimeError("No bot photos found and text fallback disabled.")

    if created_at is not None:
        post.created_at = created_at

    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def run_engagement_tick() -> None:
    """Job A: slow steady organic likes (2-4), comments (0-1), and follows (1-2)."""
    db = SessionLocal()
    try:
        recent_posts = (
            db.query(Post.id, Post.user_id)
            .order_by(desc(Post.created_at))
            .limit(60)
            .all()
        )
        creator_ids = get_creator_ids(db)
        bot_ids = pick_random_bot_ids(db, count=8)
        if not bot_ids:
            return

        # 1. Likes: 2-4 random likes on recent posts
        if recent_posts:
            like_target_count = random.randint(2, 50)
            like_rows = [
                {
                    "user_id": random.choice(bot_ids),
                    "post_id": random.choice(recent_posts)[0],
                }
                for _ in range(like_target_count)
            ]
            if like_rows:
                db.execute(mysql_insert(Like).prefix_with("IGNORE"), like_rows)

            # 2. Comments: 0-1 short natural comment
            if random.randint(0, 10) == 1:
                post_id, _ = random.choice(recent_posts)
                commenter_id = random.choice(bot_ids)
                db.add(
                    Comment(
                        user_id=commenter_id,
                        post_id=post_id,
                        content=random.choice(NATURAL_COMMENTS),
                    )
                )

        # 3. Follows: 1-2 new follows (mostly creators, occasionally other users)
        follow_target_count = random.randint(1, 2)
        follow_rows = []
        for _ in range(follow_target_count):
            follower_id = random.choice(bot_ids)
            if creator_ids and random.random() < 0.85:
                following_id = random.choice(creator_ids)
            else:
                following_id = random.choice(bot_ids)
            if follower_id != following_id:
                follow_rows.append(
                    {"follower_id": follower_id, "following_id": following_id}
                )
        if follow_rows:
            db.execute(mysql_insert(Follow).prefix_with("IGNORE"), follow_rows)

        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Error during bot engagement tick")
    finally:
        db.close()


def run_bot_post_job() -> None:
    """Job B: publish 1 random photo post from a can_post=True creator (~20/day)."""
    db = SessionLocal()
    try:
        creator_ids = get_creator_ids(db)
        if not creator_ids:
            return
        chosen_creator_id = random.choice(creator_ids)
        post = publish_bot_post_for_user(
            db,
            chosen_creator_id,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        logger.info("Bot creator %s published post %s", chosen_creator_id, post.id)
    except Exception:
        db.rollback()
        logger.exception("Error during scheduled bot post job")
    finally:
        db.close()


def run_bot_delete_job() -> None:
    """Job C: delete 1 random bot-authored post (~20/day), preserving human posts & 200 floor."""
    db = SessionLocal()
    try:
        bot_post_count = (
            db.query(func.count(Post.id))
            .join(User, Post.user_id == User.id)
            .filter(User.is_bot.is_(True))
            .scalar()
            or 0
        )

        if bot_post_count <= MIN_BOT_POSTS_FLOOR:
            return

        rand_offset = random.randint(0, bot_post_count - 1)
        post = (
            db.query(Post)
            .join(User, Post.user_id == User.id)
            .filter(User.is_bot.is_(True))
            .offset(rand_offset)
            .limit(1)
            .first()
        )

        # Strict safety check: never delete non-bot posts
        if not post or not post.author or not post.author.is_bot:
            return

        if post.media_url and post.media_url.startswith("/uploads/"):
            copied_file = UPLOADS_DIR / Path(post.media_url).name
            if copied_file.exists() and copied_file.is_file():
                copied_file.unlink()

        db.delete(post)
        db.commit()
        logger.info("Deleted bot post %s (floor=%s)", post.id, MIN_BOT_POSTS_FLOOR)
    except Exception:
        db.rollback()
        logger.exception("Error during scheduled bot delete job")
    finally:
        db.close()


class BotSchedulerManager:
    """Manages APScheduler lifecycle cleanly inside FastAPI lifespan."""

    def __init__(self) -> None:
        self.scheduler: BackgroundScheduler | None = None

    def start(self) -> None:
        if self.scheduler and self.scheduler.running:
            return

        executors = {"default": ThreadPoolExecutor(max_workers=3)}
        job_defaults = {
            "coalesce": True,
            "max_instances": 1,
            "misfire_grace_time": 30,
        }
        scheduler = BackgroundScheduler(executors=executors, job_defaults=job_defaults)

        # Job A: Slow steady engagement every 75s (+- 15s jitter => 60-90s)
        scheduler.add_job(
            run_engagement_tick,
            trigger="interval",
            seconds=75,
            jitter=15,
            id="bot_engagement_tick",
            replace_existing=True,
        )

        # Job B: ~20 new bot photo uploads per 24h (1440m / 20 = 72m, +- 10m jitter)
        scheduler.add_job(
            run_bot_post_job,
            trigger="interval",
            minutes=72,
            jitter=600,
            id="bot_daily_post",
            replace_existing=True,
        )

        # Job C: ~20 random bot post deletions per 24h (72m, +- 10m jitter)
        scheduler.add_job(
            run_bot_delete_job,
            trigger="interval",
            minutes=72,
            jitter=600,
            id="bot_daily_delete",
            replace_existing=True,
        )

        scheduler.start()
        self.scheduler = scheduler
        logger.info("Bot background scheduler started.")

    def stop(self) -> None:
        if self.scheduler and self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("Bot background scheduler stopped.")

    @property
    def is_running(self) -> bool:
        return bool(self.scheduler and self.scheduler.running)


bot_scheduler = BotSchedulerManager()


def get_bot_stats(db: Session) -> dict:
    """Return lightweight aggregate counters for /bots/stats."""
    total_bots = (
        db.query(func.count(User.id)).filter(User.is_bot.is_(True)).scalar() or 0
    )
    posting_creators = (
        db.query(func.count(User.id))
        .filter(User.is_bot.is_(True), User.can_post.is_(True))
        .scalar()
        or 0
    )
    total_bot_posts = (
        db.query(func.count(Post.id))
        .join(User, Post.user_id == User.id)
        .filter(User.is_bot.is_(True))
        .scalar()
        or 0
    )
    total_likes = db.query(func.count(Like.post_id)).scalar() or 0
    total_comments = db.query(func.count(Comment.id)).scalar() or 0
    total_follows = db.query(func.count(Follow.follower_id)).scalar() or 0

    return {
        "total_bots": int(total_bots),
        "posting_creators": int(posting_creators),
        "total_bot_posts": int(total_bot_posts),
        "total_likes": int(total_likes),
        "total_comments": int(total_comments),
        "total_follows": int(total_follows),
        "photo_pool_count": len(list_bot_photos()),
        "scheduler_running": bot_scheduler.is_running,
    }
