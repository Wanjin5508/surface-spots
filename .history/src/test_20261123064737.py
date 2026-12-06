import math

# [0, 1, 2,]

max_len = -1
num = 0

def get_sequence(x):
    seq = [x]
    if x == 1:
        return x
    
    if x % 2 == 0:
        x = x / 2
    
    else:
        x = 3 * x + 1
        
    
        
    sequence = get_sequence(x)
    





