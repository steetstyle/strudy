"""Local model -> declarative vector components and source-grounded relationships."""
import re

# Each axis is independently inferred by the local encoder. Descriptors never
# appear in a video. Combinations encode object type + its inner structure.
FRAMES = {
    'page':'written document question exam paper article language passage',
    'stack':'collection of items dataset examples layers sequence',
    'chip':'computing hardware processor device chip accelerator memory',
    'cylinder':'stored information database knowledge retrieval storage',
    'diamond':'choice selection decision alternative conditional branch',
    'hexagon':'architecture neural model algorithm method system',
    'ring':'cycle iteration step reasoning thinking evaluation',
    'tile':'number measured result data value benchmark performance',
}
ACTIONS = {
    'split':'divide a whole into distinct smaller components',
    'join':'combine separate inputs into one output',
    'flow':'generate a result or transform input into output',
    'loop':'repeat or correct using feedback',
    'contrast':'compare two different cases and their differences',
    'group':'a collection includes its individual members',
    'block':'a limitation prevents a result',
}
# The model cannot select an effect without evidence, nor execute arbitrary drawing code.
LINKS = {
    'split':r'split\w*|partition\w*|divid\w*|segment\w*|separat\w*|decompos\w*|tokeniz\w*',
    'join':r'merg\w*|combin\w*|concatenat\w*|collect\w*|summ\w*|aggregat\w*|integrat\w*|fus\w*',
    'flow':r'generat\w*|produc\w*|convert\w*|transform(?:s|ed|ing)?|transmit\w*|lead\w*|yield\w*|caus\w*|map\w*|output\w*|pass\w*|send\w*|then|followed',
    'loop':r'iterat\w*|revis\w*|feedback|repeat\w*|self[- ]correct\w*|recurr\w*|loop',
    'contrast':r'but|unlike|whereas|compar\w*|differ\w*|versus|vs|than|instead|while|both|contrast\w*',
    'group':r'include\w*|consist\w*|contain\w*|parts?|compris\w*|types?|components?',
    'block':r'prevent\w*|block\w*|cannot|unable|fail\w*|without|except|never|not',
    'focus':r'.+',
}
DENIAL = re.compile(r"\b(?:not|cannot|never|no|without|fails?|except|unable|unlikely|avoid\w*|prevent\w*|lack\w*|instead of|rather than)\b|n't\b",re.I)

def action(text, scores):
    negative = DENIAL.search(text)
    candidates = {}
    for name,score in zip(ACTIONS,scores):
        if negative and name not in ('contrast','block'):
            continue
        match = re.search(r'\b(?:'+LINKS[name]+r')\b',text,re.I)
        if match and score > .19:
            candidates[name] = float(score),match
    if not candidates:
        return 'focus',None
    name = max(candidates,key=lambda k:candidates[k][0])
    return name,candidates[name][1]
