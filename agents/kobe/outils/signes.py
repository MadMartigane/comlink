import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
from matplotlib.patches import Arc, Circle
cards=[("Attaquant","X : sans ballon\nX encerclée : porteur de balle","Placer les attaquants\nsur le schéma"),
("Défenseur","Un arc de cercle","Placer les défenseurs\nsur le schéma"),
("Déplacement","Trait plein + flèche\n(droit, courbe ou cassé)","Montrer où court\nle joueur (démarquage)"),
("Passe","Trait en pointillés + flèche\ndu passeur au receveur","Montrer le trajet\ndu ballon"),
("Dribble","Flèche en zig-zag","Montrer le trajet\ndu porteur de balle"),
("Écran","Trait plein terminé\npar une barre","Montrer où et dans quel\nsens l'écran est posé")]
fig,axs=plt.subplots(2,3,figsize=(12,8.2)); fig.patch.set_facecolor("#fff8f0")
fig.suptitle("Les 6 signes conventionnels du basket (schémas FFBB)",fontsize=17,weight="bold",color="#c2410c")
for i,(ax,(t,look,use)) in enumerate(zip(axs.flat,cards)):
    ax.set_xlim(0,10);ax.set_ylim(0,10);ax.axis("off")
    ax.add_patch(plt.Rectangle((0.2,0.2),9.6,9.6,fc="white",ec="#f97316",lw=2.5))
    ax.text(5,9,t,ha="center",fontsize=15,weight="bold",color="#9a3412")
    k=dict(color="#1e3a8a",lw=3)
    if i==0:
        for x in (3,7): ax.text(x,6.4,"X",ha="center",va="center",fontsize=34,weight="bold",color="#1e3a8a")
        ax.add_patch(Circle((7,6.4),1.0,fill=False,**k))
    elif i==1: ax.add_patch(Arc((5,5.6),3,3,theta1=20,theta2=160,**k))
    elif i==2: ax.annotate("",(8,6.8),(2,5.8),arrowprops=dict(arrowstyle="-|>",connectionstyle="arc3,rad=-0.3",color="#1e3a8a",lw=3,mutation_scale=22))
    elif i==3: ax.annotate("",(8,6.4),(2,6.4),arrowprops=dict(arrowstyle="-|>",ls=(0,(4,3)),color="#1e3a8a",lw=3,mutation_scale=22))
    elif i==4:
        x=np.linspace(2,7.4,13);y=6.4+0.5*(np.arange(13)%2*2-1);y[0]=y[-1]=6.4
        ax.plot(x,y,**k);ax.annotate("",(8.2,6.4),(7.4,6.4),arrowprops=dict(arrowstyle="-|>",color="#1e3a8a",lw=3,mutation_scale=22))
    else:
        ax.plot([2,7],[6.4,6.4],**k);ax.plot([7,7],[5.4,7.4],**k)
    ax.text(5,3.9,look,ha="center",va="center",fontsize=11,color="#374151")
    ax.text(5,1.6,use,ha="center",va="center",fontsize=11,style="italic",color="#065f46")
fig.text(0.5,0.01,"Source : SIGNES-en-Basketball-FFBB-2020.pdf (Écrire en Basketball – Les signes)",ha="center",fontsize=9,color="#6b7280")
plt.tight_layout(rect=(0,0.03,1,0.95));plt.savefig("signes.png",dpi=130,facecolor=fig.get_facecolor())
