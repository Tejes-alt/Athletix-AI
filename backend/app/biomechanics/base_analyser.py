from abc import ABC, abstractmethod
class BaseAnalyser(ABC):
    @abstractmethod
    def analyse(self,landmarks:dict,angles:dict)->dict: ...
