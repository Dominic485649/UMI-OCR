"""Check a striped test pattern against the three Spline36 polynomial segments."""
import numpy as np
from umi_resize import resize

def weight(x):
    k = int(x)
    if k >= 3:
        return 0
    a,b,c,d = [(209,-3,-453,247),(0,-156,270,-114),(0,26,-45,19)][k]
    t = x-k
    return (a+t*(b+t*(c+t*d)))/209

def test_pattern():
    stripe = np.arange(96, dtype=np.uint8)*37
    pattern = np.tile(stripe,(8,1))
    for n in (40,192):
        actual=resize(pattern,(n,8))[3]
        for j in range(8,n-8):
            pos=(j+.5)*96/n-.5
            coefficients=[weight(abs(i-pos)*min(1,n/96)) for i in range(96)]
            expected=np.clip(np.dot(stripe,coefficients)/sum(coefficients),0,255)
            assert abs(int(actual[j])-expected)<1.1, (j,actual[j],expected)
        tile=resize(pattern,(n//2,8),(24,0,48,8))
        np.testing.assert_allclose(tile[3],actual[n//4:n*3//4],atol=1)
if __name__ == '__main__':
    test_pattern()
    print('Spline36 PASS')
