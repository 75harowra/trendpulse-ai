"""Editorially prepared, source-grounded scripts for the Impossible Survivors series.

Each entry: animal ID, title, thumbnail, exact search name, six narration scenes,
six preferred visible subjects. No AI service required for short scripts.
"""
import json

EPISODES = json.loads(r'''[
  [
    "polar-bear",
    "Polar Bears Can Overheat in the Arctic",
    "TOO WARM?",
    "polar bear",
    [
      "Polar bears can actually overheat. How does an Arctic hunter stay warm?",
      "Their home is bitterly cold, yet polar bear fur traps body heat.",
      "Two layers of fur reduce heat loss, keeping warmth close to the skin.",
      "A thick layer of fat insulates the body, even in a freezing environment.",
      "Their huge paws spread body weight across the fragile surface of sea ice.",
      "Subscribe for more Impossible Survivors. Which polar bear adaptation surprises you most?"
    ],
    [
      "walking sea ice",
      "arctic",
      "fur closeup",
      "swimming",
      "walking",
      "snow"
    ]
  ],
  [
    "emperor-penguin",
    "Emperor Penguins Survive the Antarctic Winter",
    "SURVIVING THE FREEZE",
    "emperor penguin",
    [
      "Emperor penguins endure brutal Antarctic winters. How do they survive the freezing wind?",
      "Their feathers form a remarkably effective barrier between their bodies and the cold.",
      "But penguins do more than rely on their feathers alone for warmth.",
      "During winter incubation, males press together in tightly packed huddles to reduce exposure.",
      "Birds shift within the huddle, sharing the warmer shelter from the bitter wind.",
      "Subscribe for more Impossible Survivors. Could emperor penguin teamwork beat your toughest winter?"
    ],
    [
      "antarctica",
      "feathers",
      "cold",
      "huddle",
      "colony",
      "ice"
    ]
  ],
  [
    "wood-frog",
    "Wood Frogs Survive When Their Bodies Freeze",
    "FROZEN BUT ALIVE",
    "wood frog",
    [
      "Wood frogs survive even while partially frozen. How can they possibly wake up?",
      "When winter arrives, they shelter above ground in places exposed to freezing temperatures.",
      "Their liver releases glucose, helping protect delicate cells as the surrounding tissues freeze.",
      "Ice forms outside the cells instead of destroying them from within the body.",
      "As spring returns, the frogs thaw out and become active again.",
      "Subscribe for more Impossible Survivors. Could you imagine surviving winter like a wood frog?"
    ],
    [
      "close up",
      "forest",
      "macro",
      "leaf litter",
      "pond",
      "wildlife"
    ]
  ],
  [
    "arctic-fox",
    "Arctic Foxes Beat the Polar Deep Freeze",
    "BUILT FOR ICE",
    "arctic fox",
    [
      "Arctic foxes survive bitter polar cold. Their paws hide an extraordinary advantage.",
      "Their dense winter coats keep precious body warmth from escaping into the freezing air.",
      "Specialized blood circulation helps protect their paws as they travel across icy terrain.",
      "Their specialized circulation helps reduce heat loss in the paws when travelling across snow.",
      "Together, these adaptations help the fox travel across sea ice looking for food.",
      "Subscribe for more Impossible Survivors. Would you choose arctic fox fur or paws?"
    ],
    [
      "snow",
      "winter",
      "paws",
      "fur",
      "ice",
      "walking"
    ]
  ],
  [
    "desert-pupfish",
    "Desert Pupfish Survive Hot Salt Springs",
    "HOT SALTY WATER",
    "desert pupfish",
    [
      "Desert pupfish tolerate unusually hot water. But heat is only the first challenge.",
      "Some isolated desert springs are both extremely salty and low in dissolved oxygen.",
      "The fish can tolerate this combination of conditions better than many other fish.",
      "Their specialized tolerance allows them to live where sensitive freshwater species struggle.",
      "These waters are not boiling, and desert pupfish still have real survival limits.",
      "Subscribe for more Impossible Survivors. Which challenge surprises you most about desert pupfish?"
    ],
    [
      "swimming",
      "water",
      "spring",
      "fish",
      "underwater",
      "habitat"
    ]
  ],
  [
    "naked-mole-rat",
    "Naked Mole-Rats Survive Oxygen Deprivation",
    "LOW OXYGEN",
    "naked mole rat",
    [
      "Naked mole rats tolerate extremely low oxygen. Their underground lifestyle holds the clue.",
      "Crowded burrows can have limited oxygen, making ordinary breathing conditions especially challenging.",
      "When oxygen is scarce, they reduce energy use to help protect their organs.",
      "The animals can switch to a pathway that uses fructose without oxygen.",
      "This adaptation helps for limited periods, but the animals cannot survive forever without air.",
      "Subscribe for more Impossible Survivors. What surprises you about the naked mole rat?"
    ],
    [
      "burrow",
      "underground",
      "close up",
      "rodent",
      "colony",
      "animal"
    ]
  ],
  [
    "tardigrade",
    "Tardigrades Survive by Drying Themselves Out",
    "PAUSE LIFE",
    "tardigrade",
    [
      "Tardigrades can survive extreme dehydration. Their secret is an extraordinary pause in life.",
      "Active water bears need moisture, yet their habitat can dry out around them.",
      "They curl into a dormant form called a tun, and their metabolism slows dramatically.",
      "This state can protect them against conditions that would destroy many active animals.",
      "When water returns, some can become active again, but they are not immortal.",
      "Subscribe for more Impossible Survivors. Which tardigrade ability would you most want to study?"
    ],
    [
      "microscope",
      "macro",
      "water bear",
      "microscopic",
      "moving",
      "microscopy"
    ]
  ],
  [
    "african-lungfish",
    "African Lungfish Survive Without Water",
    "WAITING FOR RAIN",
    "African lungfish",
    [
      "African lungfish can survive drought underground. What happens when their water disappears?",
      "As their habitat dries, lungfish can burrow down into the remaining soft mud.",
      "They make a protective mucus cocoon, sheltering themselves as the surrounding water vanishes.",
      "Instead of living normally, they reduce their metabolism and enter a dormant state.",
      "Their ability to breathe air helps them wait for better conditions to return.",
      "Subscribe for more Impossible Survivors. Which African lungfish adaptation surprises you most?"
    ],
    [
      "swimming",
      "aquarium",
      "fish",
      "underwater",
      "close up",
      "mud"
    ]
  ],
  [
    "weddell-seal",
    "Weddell Seals Hunt Beneath Antarctic Ice",
    "TRAPPED UNDER ICE",
    "Weddell seal",
    [
      "Weddell seals hunt under solid ice. How do these mammals keep breathing?",
      "The ice overhead provides shelter, but it blocks direct access to the air.",
      "Weddell seals must return to openings in the ice whenever they need breath.",
      "They can use their teeth to maintain holes in the ice above them.",
      "These precious openings allow them to move beneath the ice without being trapped forever.",
      "Subscribe for more Impossible Survivors. Would you dare dive beneath the ice like Weddell seals?"
    ],
    [
      "antarctica",
      "swimming",
      "ice",
      "underwater",
      "snow",
      "breathing"
    ]
  ],
  [
    "brine-shrimp",
    "Brine Shrimp Survive Extreme Salt Lakes",
    "SURVIVING SALT",
    "brine shrimp",
    [
      "Brine shrimp survive remarkably salty water. But changing seasons create another serious threat.",
      "In the Great Salt Lake, these tiny crustaceans flourish despite the harsh salinity.",
      "When conditions become difficult, females can release embryos inside tough, protective cysts.",
      "The embryos pause development within these shells, waiting for the environment to improve.",
      "When favorable conditions return, the young can develop and hatch into the water.",
      "Subscribe for more Impossible Survivors. Which brine shrimp survival strategy fascinates you most?"
    ],
    [
      "swimming",
      "microscope",
      "macro",
      "artemia",
      "water",
      "cysts"
    ]
  ],
  [
    "fennec-fox",
    "Fennec Foxes Survive the Desert Heat",
    "DESERT COOLING",
    "fennec fox",
    [
      "Fennec foxes survive fierce desert heat. Their oversized ears help solve the mystery.",
      "Their ears allow body heat to escape while helping locate prey under sand.",
      "Heavy fur on their paws also protects their feet from the hot desert surface.",
      "Those clever adaptations help them travel through the challenging conditions of the sandy desert.",
      "They can also obtain some of the water they need from their food.",
      "Subscribe for more Impossible Survivors. Which fennec fox adaptation surprises you most?"
    ],
    [
      "desert",
      "ears",
      "sand",
      "paws",
      "walking",
      "close up"
    ]
  ],
  [
    "jellyfish",
    "Jellyfish Survive Without a Brain or Heart",
    "NO BRAIN NO HEART",
    "jellyfish",
    [
      "Jellyfish survive without brains or hearts. How does such a simple animal function?",
      "Much of a jellyfish is water, with a jellylike layer between its tissues.",
      "Without a central brain, a network of nerves detects light and other stimuli.",
      "Its simple digestive cavity helps process food, using a single opening to the outside.",
      "Such a body can respond to surroundings without the organs we usually expect.",
      "Subscribe for more Impossible Survivors. Which jellyfish adaptation surprises you most?"
    ],
    [
      "underwater",
      "swimming",
      "tentacles",
      "ocean",
      "close up",
      "water"
    ]
  ]
]''')
BY_ID = {row[0]: row for row in EPISODES}
