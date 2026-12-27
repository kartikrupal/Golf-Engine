from engine.state import State

def validate_round(state: State):
    holes = state.get('holes', [])
    error = []
    
    if len(holes) != 18 and len(holes) != 9:
        error.append(f"Incorrect Number of Holes: {len(holes)}")
        return {
            "validate_round": {
                'valid': False,
                'error': error
            }
        }

    for hole in holes:
        if hole['strokes'] < 1:
            error.append(f"No. of strokes are invalid on hole {hole.get('hole_number')}")
            return {
                "validate_round": {
                    'valid': False,
                    'error': error
                }
            }

    return {
        "validate_round": {
            'valid': True,
            'error': []
        }
    }